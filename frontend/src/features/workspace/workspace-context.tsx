"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  getBrowserStorage,
  loadWorkspaceDataResult,
  persistWorkspaceData,
  workspaceRepository,
  type WorkspaceStorageState,
} from "@/features/workspace/workspace-repository";
import type { Project, ProjectDraft, Task, TaskDraft, WorkspaceData } from "@/features/workspace/workspace-types";

type WorkspaceContextValue = {
  data: WorkspaceData;
  isHydrated: boolean;
  storageState: WorkspaceStorageState | "pending";
  storageWarning: string;
  createProject: (draft: ProjectDraft) => Project;
  updateProject: (id: string, draft: ProjectDraft) => void;
  deleteProject: (id: string) => Project | null;
  createTask: (projectId: string, draft: TaskDraft) => Task | null;
  updateTask: (id: string, draft: TaskDraft) => void;
  deleteTask: (id: string) => void;
  resetDemoData: () => void;
};

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const initialData = workspaceRepository.getWorkspaceData();
  const [data, setData] = useState<WorkspaceData>(initialData);
  const dataRef = useRef(data);
  const [isHydrated, setIsHydrated] = useState(false);
  const [storageState, setStorageState] = useState<WorkspaceStorageState | "pending">("pending");
  const [storageWarning, setStorageWarning] = useState("");

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => {
      const result = loadWorkspaceDataResult(getBrowserStorage());
      dataRef.current = result.data;
      setData(result.data);
      setStorageState(result.storageState);
      setStorageWarning(result.warning ?? "");
      setIsHydrated(true);
    });
    return () => window.cancelAnimationFrame(frame);
  }, []);

  function commit(nextData: WorkspaceData) {
    dataRef.current = nextData;
    setData(nextData);
    const result = persistWorkspaceData(getBrowserStorage(), nextData);
    setStorageState(result.ok ? "available" : "unavailable");
    setStorageWarning(result.warning ?? "");
  }

  function createProject(draft: ProjectDraft) {
    const result = workspaceRepository.createProject(dataRef.current, draft);
    commit(result.data);
    return result.project;
  }

  function updateProject(id: string, draft: ProjectDraft) {
    commit(workspaceRepository.updateProject(dataRef.current, id, draft));
  }

  function deleteProject(id: string) {
    const result = workspaceRepository.deleteProject(dataRef.current, id);
    commit(result.data);
    return result.project;
  }

  function createTask(projectId: string, draft: TaskDraft) {
    const result = workspaceRepository.createTask(dataRef.current, projectId, draft);
    if (!result) return null;
    commit(result.data);
    return result.task;
  }

  function updateTask(id: string, draft: TaskDraft) {
    commit(workspaceRepository.updateTask(dataRef.current, id, draft));
  }

  function deleteTask(id: string) {
    commit(workspaceRepository.deleteTask(dataRef.current, id));
  }

  function resetDemoData() {
    const initialData = workspaceRepository.getWorkspaceData();
    commit(initialData);
  }

  const value = {
    data,
    isHydrated,
    storageState,
    storageWarning,
    createProject,
    updateProject,
    deleteProject,
    createTask,
    updateTask,
    deleteTask,
    resetDemoData,
  };
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return context;
}
