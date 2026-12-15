"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/features/auth/auth-context";
import { apiWorkspaceRepository } from "./workspace-api-repository";
import {
  fingerprintLegacyWorkspace,
  getMigrationDismissed,
  importPayloadByteLength,
  MAX_IMPORT_BODY_BYTES,
  readLegacyWorkspaceForMigration,
  readMigrationMarker,
  setMigrationDismissed,
  verifyImportedWorkspace,
  writeMigrationMarker,
  type LegacyWorkspaceInspection,
  type MigrationIssue,
} from "./workspace-migration.ts";
import { getBrowserStorage } from "./workspace-repository.ts";
import type { WorkspaceImportResponse } from "./workspace-api.ts";
import type { Project, ProjectDraft, Task, TaskDraft, WorkspaceData } from "./workspace-types";

export type WorkspaceLoadState = "loading" | "ready" | "error";

export type MigrationState = "checking" | "none" | "empty" | "invalid" | "deferred" | "ready" | "oversized" | "importing" | "verifying" | "verified" | "failed" | "conflict" | "ambiguous";

type MigrationContextValue = {
  state: MigrationState;
  inspection: LegacyWorkspaceInspection | null;
  issues: MigrationIssue[];
  message: string;
  markerWarning: string;
  importResult: WorkspaceImportResponse | null;
  isPanelOpen: boolean;
  hasLegacyData: boolean;
  open: () => void;
  dismiss: () => void;
  importWorkspace: () => Promise<void>;
  verifyImport: () => Promise<void>;
};

type WorkspaceContextValue = {
  data: WorkspaceData;
  isHydrated: boolean;
  loadState: WorkspaceLoadState;
  loadError: string;
  refreshError: string;
  isRefreshing: boolean;
  pendingMutation: string | null;
  mutationError: string;
  retry: () => void;
  refresh: () => Promise<void>;
  createProject: (draft: ProjectDraft) => Promise<Project>;
  updateProject: (id: string, draft: ProjectDraft) => Promise<Project>;
  deleteProject: (id: string) => Promise<void>;
  createTask: (projectId: string, draft: TaskDraft) => Promise<Task>;
  updateTask: (id: string, draft: TaskDraft) => Promise<Task>;
  deleteTask: (id: string) => Promise<void>;
  migration: MigrationContextValue;
};

const emptyWorkspace: WorkspaceData = { projects: [], tasks: [] };
const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function messageForError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return "The workspace could not be loaded. Try again.";
}

function migrationMessageForIssue(issue: MigrationIssue): string {
  return issue.field ? `${issue.field}: ${issue.message}` : issue.message;
}

function migrationStateForInspection(inspection: LegacyWorkspaceInspection): MigrationState {
  if (inspection.kind === "missing") return "none";
  if (inspection.kind === "empty") return "empty";
  if (inspection.kind === "invalid" || inspection.kind === "unavailable") return "invalid";
  if (inspection.kind === "oversized") return "oversized";
  return "ready";
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const { user, sessionGeneration } = useAuth();
  const workspaceKey = `${user?.id ?? "anonymous"}:${sessionGeneration}`;
  return <WorkspaceAccountProvider key={workspaceKey} accountId={user?.id ?? null}>{children}</WorkspaceAccountProvider>;
}

function WorkspaceAccountProvider({ children, accountId }: { children: React.ReactNode; accountId: string | null }) {
  const { handleSessionExpired } = useAuth();
  const accountGenerationRef = useRef(0);
  const accountIdRef = useRef(accountId);
  const [data, setData] = useState<WorkspaceData>(emptyWorkspace);
  const dataRef = useRef(data);
  const [loadState, setLoadState] = useState<WorkspaceLoadState>("loading");
  const [loadError, setLoadError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [pendingMutation, setPendingMutation] = useState<string | null>(null);
  const pendingMutationRef = useRef<string | null>(null);
  const [mutationError, setMutationError] = useState("");
  const requestIdRef = useRef(0);
  const activeControllerRef = useRef<AbortController | null>(null);
  const hasLoadedRef = useRef(false);
  const migrationBusyRef = useRef(false);
  const [migrationState, setMigrationState] = useState<MigrationState>("checking");
  const [migrationInspection, setMigrationInspection] = useState<LegacyWorkspaceInspection | null>(null);
  const [migrationIssues, setMigrationIssues] = useState<MigrationIssue[]>([]);
  const [migrationMessage, setMigrationMessage] = useState("");
  const [migrationMarkerWarning, setMigrationMarkerWarning] = useState("");
  const [migrationImportResult, setMigrationImportResult] = useState<WorkspaceImportResponse | null>(null);
  const [migrationPanelOpen, setMigrationPanelOpen] = useState(false);

  const loadWorkspace = useCallback(async (initial: boolean): Promise<WorkspaceData | null> => {
    if (!accountId) return null;
    const accountGeneration = accountGenerationRef.current;
    const requestId = ++requestIdRef.current;
    activeControllerRef.current?.abort();
    const controller = new AbortController();
    activeControllerRef.current = controller;
    if (initial && !hasLoadedRef.current) setLoadState("loading");
    if (!initial) setIsRefreshing(true);

    try {
      const nextData = await apiWorkspaceRepository.loadWorkspace({ signal: controller.signal });
      if (requestId !== requestIdRef.current || accountGeneration !== accountGenerationRef.current || accountIdRef.current !== accountId) return null;
      dataRef.current = nextData;
      setData(nextData);
      setLoadState("ready");
      setLoadError("");
      setRefreshError("");
      hasLoadedRef.current = true;
      return nextData;
    } catch (error) {
      if (requestId !== requestIdRef.current || accountGeneration !== accountGenerationRef.current || controller.signal.aborted) return null;
      if (error instanceof ApiError && error.code === "AUTHENTICATION_REQUIRED") {
        handleSessionExpired();
        return null;
      }
      const message = messageForError(error);
      if (initial && !hasLoadedRef.current) setLoadError(message);
      else setRefreshError(message);
      if (initial && !hasLoadedRef.current) setLoadState("error");
      return null;
    } finally {
      if (requestId === requestIdRef.current && accountGeneration === accountGenerationRef.current) {
        setIsRefreshing(false);
        activeControllerRef.current = null;
      }
    }
  }, [accountId, handleSessionExpired]);

  useEffect(() => {
    const timer = window.setTimeout(() => { void loadWorkspace(true); }, 0);
    return () => {
      window.clearTimeout(timer);
      requestIdRef.current += 1;
      activeControllerRef.current?.abort();
    };
  }, [loadWorkspace]);

  useEffect(() => {
    if (!accountId || loadState !== "ready") return;
    let active = true;
    const storage = getBrowserStorage();
    const inspect = async () => {
      const inspection = readLegacyWorkspaceForMigration(storage);
      if (!active) return;
      if (inspection.payload && (inspection.kind === "ready" || inspection.kind === "oversized")) {
        inspection.fingerprint = await fingerprintLegacyWorkspace(inspection.payload);
      }
      if (!active) return;
      setMigrationInspection(inspection);
      setMigrationIssues(inspection.issues);
      if (inspection.kind === "ready" && inspection.fingerprint && readMigrationMarker(storage, accountId)?.fingerprint === inspection.fingerprint) {
        setMigrationState("verified");
        setMigrationMessage("This legacy workspace was previously imported and verified. The original browser data remains available as a backup.");
      } else if (getMigrationDismissed(storage, accountId) && inspection.kind !== "unavailable") {
        setMigrationState("deferred");
        setMigrationMessage("The legacy workspace migration is deferred. You can review it from the workspace navigation.");
      } else {
        setMigrationState(migrationStateForInspection(inspection));
        setMigrationMessage(inspection.issues[0] ? migrationMessageForIssue(inspection.issues[0]) : "");
      }
    };
    void inspect();
    return () => { active = false; };
  }, [accountId, loadState]);

  const retry = useCallback(() => {
    void loadWorkspace(true);
  }, [loadWorkspace]);

  const refresh = useCallback(async () => {
    await loadWorkspace(false);
  }, [loadWorkspace]);

  const runMutation = useCallback(async <T,>(name: string, operation: () => Promise<T>): Promise<T> => {
    if (pendingMutationRef.current) {
      throw new ApiError("Another workspace change is still being saved.", "MUTATION_PENDING");
    }
    pendingMutationRef.current = name;
    setPendingMutation(name);
    setMutationError("");
    try {
      const result = await operation();
      const refreshed = await loadWorkspace(false);
      if (!refreshed) setRefreshError("The change was saved, but the workspace refresh failed. Retry loading to confirm it.");
      return result;
    } catch (error) {
      if (error instanceof ApiError && error.code === "AUTHENTICATION_REQUIRED") handleSessionExpired();
      setMutationError(messageForError(error));
      throw error;
    } finally {
      pendingMutationRef.current = null;
      setPendingMutation(null);
    }
  }, [handleSessionExpired, loadWorkspace]);

  const createProject = useCallback((draft: ProjectDraft) => runMutation("create-project", () => apiWorkspaceRepository.createProject(draft)), [runMutation]);
  const updateProject = useCallback((id: string, draft: ProjectDraft) => runMutation("update-project", () => apiWorkspaceRepository.updateProject(id, draft)), [runMutation]);
  const deleteProject = useCallback((id: string) => runMutation("delete-project", () => apiWorkspaceRepository.deleteProject(id)), [runMutation]);
  const createTask = useCallback((projectId: string, draft: TaskDraft) => runMutation("create-task", () => apiWorkspaceRepository.createTask(projectId, draft)), [runMutation]);
  const updateTask = useCallback((id: string, draft: TaskDraft) => runMutation("update-task", () => apiWorkspaceRepository.updateTask(id, draft)), [runMutation]);
  const deleteTask = useCallback((id: string) => runMutation("delete-task", () => apiWorkspaceRepository.deleteTask(id)), [runMutation]);

  const openMigration = useCallback(() => {
    setMigrationPanelOpen(true);
    if (migrationInspection && ["deferred", "failed", "conflict"].includes(migrationState)) {
      setMigrationState(migrationStateForInspection(migrationInspection));
      setMigrationMessage(migrationInspection.issues[0] ? migrationMessageForIssue(migrationInspection.issues[0]) : "");
    }
    if (accountId) setMigrationDismissed(getBrowserStorage(), accountId, false);
  }, [accountId, migrationInspection, migrationState]);

  const dismissMigration = useCallback(() => {
    setMigrationPanelOpen(false);
    if (!["importing", "verifying", "verified"].includes(migrationState)) {
      setMigrationState("deferred");
      setMigrationMessage("The legacy workspace migration is deferred. You can review it from the workspace navigation.");
      if (accountId) setMigrationDismissed(getBrowserStorage(), accountId, true);
    }
  }, [accountId, migrationState]);

  const importWorkspace = useCallback(async () => {
    if (migrationBusyRef.current || !migrationInspection?.payload || migrationState !== "ready") return;
    const storage = getBrowserStorage();
    const current = readLegacyWorkspaceForMigration(storage);
    if (!current.payload || current.kind !== "ready") {
      setMigrationInspection(current);
      setMigrationIssues(current.issues);
      setMigrationState(migrationStateForInspection(current));
      setMigrationMessage(current.issues[0] ? migrationMessageForIssue(current.issues[0]) : "The legacy workspace is no longer available for import.");
      return;
    }
    current.fingerprint = await fingerprintLegacyWorkspace(current.payload);
    if (!migrationInspection.fingerprint || current.fingerprint !== migrationInspection.fingerprint) {
      setMigrationInspection(current);
      setMigrationIssues(current.issues);
      setMigrationState("failed");
      setMigrationMessage("The legacy browser workspace changed before import. Review the updated data before trying again.");
      return;
    }
    if (importPayloadByteLength(current.payload) > MAX_IMPORT_BODY_BYTES) {
      setMigrationInspection({ ...current, kind: "oversized", issues: [{ code: "payload_size", message: "The serialized workspace exceeds the backend import limit." }] });
      setMigrationState("oversized");
      setMigrationMessage("The workspace is too large for one atomic import. No records were submitted.");
      return;
    }

    migrationBusyRef.current = true;
    setMigrationImportResult(null);
    setMigrationMarkerWarning("");
    setMigrationIssues([]);
    setMigrationState("importing");
    setMigrationMessage("Importing the original workspace atomically. The browser backup is unchanged.");
    try {
      const response = await apiWorkspaceRepository.importWorkspace(current.payload);
      setMigrationImportResult(response);
      setMigrationState("verifying");
      setMigrationMessage("Import completed. Reading the complete database workspace to verify it.");
      const readback = await loadWorkspace(false);
      if (!readback) {
        setMigrationState("ambiguous");
        setMigrationMessage("The import may have committed, but database readback failed. Do not submit a different workspace; retry verification with the original data.");
        return;
      }
      const verificationIssues = verifyImportedWorkspace(current.payload, response, readback);
      if (verificationIssues.length > 0) {
        setMigrationIssues(verificationIssues);
        setMigrationState("ambiguous");
        setMigrationMessage("The database response did not match the original workspace, so migration is not marked verified.");
        return;
      }
      const marker = writeMigrationMarker(storage, accountId ?? "", current.fingerprint);
      if (!marker.ok && marker.warning) setMigrationMarkerWarning(marker.warning);
      setMigrationState("verified");
      setMigrationMessage("The workspace was imported and the complete database readback was verified.");
    } catch (error) {
      if (error instanceof ApiError && error.code === "AUTHENTICATION_REQUIRED") {
        handleSessionExpired();
      } else if (error instanceof ApiError && error.status === 409) {
        setMigrationState("conflict");
        setMigrationMessage("The database already contains a different workspace. Nothing was overwritten or merged.");
      } else if (error instanceof ApiError && error.status === 413) {
        setMigrationState("oversized");
        setMigrationMessage("The backend rejected this workspace because it exceeds the atomic import size limit. No partial import was attempted.");
      } else if (error instanceof ApiError && error.status === 422) {
        setMigrationIssues(error.fields?.map((field) => ({ code: field.code, field: field.field, message: field.message })) ?? []);
        setMigrationState("failed");
        setMigrationMessage("The backend rejected the legacy workspace validation. The original browser data remains unchanged.");
      } else if (error instanceof ApiError && error.status === 403) {
        setMigrationState("failed");
        setMigrationMessage("The import was rejected by the request security policy. The original browser data remains unchanged.");
      } else if (error instanceof ApiError && ["NETWORK_ERROR", "TIMEOUT", "CANCELLED"].includes(error.code)) {
        setMigrationState("ambiguous");
        setMigrationMessage("The import outcome is uncertain because the connection failed. It may have committed. Check the current workspace before deciding what to do next; the original browser backup remains unchanged.");
      } else {
        setMigrationState("failed");
        setMigrationMessage(messageForError(error));
      }
    } finally {
      migrationBusyRef.current = false;
    }
  }, [accountId, handleSessionExpired, loadWorkspace, migrationInspection, migrationState]);

  const verifyImport = useCallback(async () => {
    if (!accountId || !migrationInspection?.payload || !migrationInspection.fingerprint || !migrationImportResult) return;
    setMigrationState("verifying");
    setMigrationMessage("Reading the current database workspace to determine whether the import committed.");
    const readback = await loadWorkspace(false);
    if (!readback) {
      setMigrationState("ambiguous");
      setMigrationMessage("The current workspace could not be read. Do not resubmit the import while its outcome is uncertain.");
      return;
    }
    const verificationResponse = migrationImportResult ?? { result: "imported" as const, project_count: migrationInspection.payload.projects.length, task_count: migrationInspection.payload.tasks.length };
    const issues = verifyImportedWorkspace(migrationInspection.payload, verificationResponse, readback);
    if (issues.length > 0) {
      setMigrationIssues(issues);
      setMigrationState("ambiguous");
      setMigrationMessage("The current database workspace does not match the legacy backup. No automatic merge or retry was performed.");
      return;
    }
    const marker = writeMigrationMarker(getBrowserStorage(), accountId, migrationInspection.fingerprint);
    if (!marker.ok && marker.warning) setMigrationMarkerWarning(marker.warning);
    if (!migrationImportResult) setMigrationImportResult(verificationResponse);
    setMigrationState("verified");
    setMigrationMessage("The existing database workspace matches the original data and was verified without another import.");
  }, [accountId, loadWorkspace, migrationImportResult, migrationInspection]);

  const migrationValue = useMemo<MigrationContextValue>(() => ({
    state: migrationState,
    inspection: migrationInspection,
    issues: migrationIssues,
    message: migrationMessage,
    markerWarning: migrationMarkerWarning,
    importResult: migrationImportResult,
    isPanelOpen: migrationPanelOpen,
    hasLegacyData: Boolean(migrationInspection && migrationInspection.kind !== "missing"),
    open: openMigration,
    dismiss: dismissMigration,
    importWorkspace,
    verifyImport,
  }), [dismissMigration, importWorkspace, migrationImportResult, migrationInspection, migrationIssues, migrationMarkerWarning, migrationMessage, migrationPanelOpen, migrationState, openMigration, verifyImport]);

  const value = useMemo<WorkspaceContextValue>(() => ({
    data,
    isHydrated: loadState === "ready",
    loadState,
    loadError,
    refreshError,
    isRefreshing,
    pendingMutation,
    mutationError,
    retry,
    refresh,
    createProject,
    updateProject,
    deleteProject,
    createTask,
    updateTask,
    deleteTask,
    migration: migrationValue,
  }), [createProject, createTask, data, deleteProject, deleteTask, isRefreshing, loadError, loadState, migrationValue, mutationError, pendingMutation, refresh, refreshError, retry, updateProject, updateTask]);

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return context;
}
