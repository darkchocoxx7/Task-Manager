import type { ProjectStatus, TaskPriority, TaskStatus, WorkspaceData } from "./workspace-types.ts";

export const DEMO_STORAGE_KEY = "task-manager-v2-demo-workspace";
export const MIGRATION_MARKER_KEY = "task-manager-v4-migration-complete-v1";
export const MIGRATION_DISMISSED_SESSION_KEY = "task-manager-v4-migration-dismissed-v1";

export const MAX_IMPORT_PROJECTS = 500;
export const MAX_IMPORT_TASKS = 5_000;
export const MAX_IMPORT_NAME_LENGTH = 200;
export const MAX_IMPORT_TEXT_LENGTH = 5_000;
export const MAX_IMPORT_BODY_BYTES = 2 * 1024 * 1024;

const SAFE_IDENTIFIER_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,254}$/;
const PROJECT_STATUSES = new Set<ProjectStatus>(["On track", "At risk", "Planning"]);
const TASK_STATUSES = new Set<TaskStatus>(["In progress", "Todo", "Completed"]);
const TASK_PRIORITIES = new Set<TaskPriority>(["High", "Medium", "Low"]);

export type LegacyWorkspacePayload = {
  projects: Array<{
    id: string;
    name: string;
    description: string;
    progress: number;
    status: ProjectStatus;
  }>;
  tasks: Array<{
    id: string;
    title: string;
    description: string;
    projectId: string;
    projectName: string;
    priority: TaskPriority;
    status: TaskStatus;
    dueDate: string;
  }>;
};

export type MigrationIssue = {
  code: string;
  field?: string;
  message: string;
};

export type LegacyWorkspaceInspection = {
  kind: "unavailable" | "missing" | "empty" | "invalid" | "oversized" | "ready";
  payload?: LegacyWorkspacePayload;
  issues: MigrationIssue[];
  projectCount: number;
  taskCount: number;
  serializedBytes: number;
  fingerprint?: string;
};

export type MigrationMarker = {
  version: 1;
  fingerprint: string;
  verifiedAt: string;
};

export type WorkspaceImportResponse = {
  result: "imported";
  project_count: number;
  task_count: number;
};

type LegacyProjectRecord = LegacyWorkspacePayload["projects"][number];
type LegacyTaskRecord = LegacyWorkspacePayload["tasks"][number];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasExactKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  const actual = Object.keys(value).sort();
  return actual.length === keys.length && actual.every((key, index) => key === [...keys].sort()[index]);
}

function isNonEmptyText(value: unknown, maxLength: number): value is string {
  return typeof value === "string" && value.trim().length > 0 && value.length <= maxLength;
}

function isSafeIdentifier(value: unknown): value is string {
  return typeof value === "string" && SAFE_IDENTIFIER_PATTERN.test(value);
}

function isValidDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function isLegacyProjectRecord(value: Record<string, unknown>): value is LegacyProjectRecord {
  return isSafeIdentifier(value.id)
    && isNonEmptyText(value.name, MAX_IMPORT_NAME_LENGTH)
    && isNonEmptyText(value.description, MAX_IMPORT_TEXT_LENGTH)
    && typeof value.progress === "number"
    && Number.isFinite(value.progress)
    && value.progress >= 0
    && value.progress <= 100
    && typeof value.status === "string"
    && PROJECT_STATUSES.has(value.status as ProjectStatus);
}

function isLegacyTaskRecord(value: Record<string, unknown>): value is LegacyTaskRecord {
  return isSafeIdentifier(value.id)
    && isNonEmptyText(value.title, MAX_IMPORT_NAME_LENGTH)
    && isNonEmptyText(value.description, MAX_IMPORT_TEXT_LENGTH)
    && isSafeIdentifier(value.projectId)
    && isNonEmptyText(value.projectName, MAX_IMPORT_NAME_LENGTH)
    && typeof value.priority === "string"
    && TASK_PRIORITIES.has(value.priority as TaskPriority)
    && typeof value.status === "string"
    && TASK_STATUSES.has(value.status as TaskStatus)
    && isValidDate(value.dueDate);
}

function addIssue(issues: MigrationIssue[], issue: MigrationIssue): void {
  if (issues.length < 20) issues.push(issue);
}

function validatePayload(value: unknown): { payload?: LegacyWorkspacePayload; issues: MigrationIssue[]; projectCount: number; taskCount: number } {
  const issues: MigrationIssue[] = [];
  if (!isRecord(value) || !hasExactKeys(value, ["projects", "tasks"])) {
    return { issues: [{ code: "invalid_structure", message: "The stored workspace must contain only projects and tasks arrays." }], projectCount: 0, taskCount: 0 };
  }
  if (!Array.isArray(value.projects) || !Array.isArray(value.tasks)) {
    return { issues: [{ code: "invalid_structure", message: "The stored projects and tasks values must both be arrays." }], projectCount: 0, taskCount: 0 };
  }

  const projects = value.projects;
  const tasks = value.tasks;
  if (projects.length > MAX_IMPORT_PROJECTS) addIssue(issues, { code: "project_limit", field: "projects", message: `The workspace contains more than ${MAX_IMPORT_PROJECTS} projects.` });
  if (tasks.length > MAX_IMPORT_TASKS) addIssue(issues, { code: "task_limit", field: "tasks", message: `The workspace contains more than ${MAX_IMPORT_TASKS} tasks.` });

  const projectIds = new Set<string>();
  const allIds = new Set<string>();
  const validProjects: LegacyWorkspacePayload["projects"] = [];
  projects.forEach((value, index) => {
    const field = `projects.${index}`;
    if (!isRecord(value) || !hasExactKeys(value, ["id", "name", "description", "progress", "status"])) {
      addIssue(issues, { code: "invalid_record", field, message: "Project fields do not match the V2 workspace format." });
      return;
    }
    if (!isLegacyProjectRecord(value)) {
      addIssue(issues, { code: "invalid_record", field, message: "Project contains an invalid identifier, text field, progress value, or status." });
      return;
    }
    if (projectIds.has(value.id)) addIssue(issues, { code: "duplicate_id", field: `${field}.id`, message: "Project identifier is duplicated." });
    projectIds.add(value.id);
    allIds.add(value.id);
    validProjects.push({ id: value.id, name: value.name, description: value.description, progress: value.progress, status: value.status as ProjectStatus });
  });

  const validTasks: LegacyWorkspacePayload["tasks"] = [];
  tasks.forEach((value, index) => {
    const field = `tasks.${index}`;
    if (!isRecord(value) || !hasExactKeys(value, ["id", "title", "description", "projectId", "projectName", "priority", "status", "dueDate"])) {
      addIssue(issues, { code: "invalid_record", field, message: "Task fields do not match the V2 workspace format." });
      return;
    }
    if (!isLegacyTaskRecord(value)) {
      addIssue(issues, { code: "invalid_record", field, message: "Task contains an invalid identifier, relationship, text field, status, priority, or date." });
      return;
    }
    if (allIds.has(value.id)) addIssue(issues, { code: "duplicate_id", field: `${field}.id`, message: "Task identifier collides with another workspace record." });
    if (!projectIds.has(value.projectId)) addIssue(issues, { code: "orphan_task", field: `${field}.projectId`, message: "Task must reference a project in the stored workspace." });
    allIds.add(value.id);
    validTasks.push({ id: value.id, title: value.title, description: value.description, projectId: value.projectId, projectName: value.projectName, priority: value.priority as TaskPriority, status: value.status as TaskStatus, dueDate: value.dueDate });
  });

  if (issues.length > 20) issues.splice(20, issues.length, { code: "more_errors", message: "Additional validation problems are present." });
  if (issues.length > 0) return { issues, projectCount: projects.length, taskCount: tasks.length };
  return { payload: { projects: validProjects, tasks: validTasks }, issues, projectCount: projects.length, taskCount: tasks.length };
}

function serializedPayload(payload: LegacyWorkspacePayload): string {
  return JSON.stringify({
    projects: payload.projects.map((project) => ({ id: project.id, name: project.name, description: project.description, progress: project.progress, status: project.status })),
    tasks: payload.tasks.map((task) => ({ id: task.id, title: task.title, description: task.description, projectId: task.projectId, projectName: task.projectName, priority: task.priority, status: task.status, dueDate: task.dueDate })),
  });
}

function byteLength(value: string): number {
  return new TextEncoder().encode(value).byteLength;
}

export function readLegacyWorkspaceForMigration(storage: Storage | undefined): LegacyWorkspaceInspection {
  if (!storage) return { kind: "unavailable", issues: [{ code: "storage_unavailable", message: "Browser storage could not be accessed." }], projectCount: 0, taskCount: 0, serializedBytes: 0 };
  let stored: string | null;
  try {
    stored = storage.getItem(DEMO_STORAGE_KEY);
  } catch {
    return { kind: "unavailable", issues: [{ code: "storage_unavailable", message: "Browser storage could not be read. The original data was not changed." }], projectCount: 0, taskCount: 0, serializedBytes: 0 };
  }
  if (stored === null) return { kind: "missing", issues: [], projectCount: 0, taskCount: 0, serializedBytes: 0 };

  let parsed: unknown;
  try {
    parsed = JSON.parse(stored);
  } catch {
    return { kind: "invalid", issues: [{ code: "invalid_json", message: "The stored workspace is not valid JSON. The original value was not changed." }], projectCount: 0, taskCount: 0, serializedBytes: byteLength(stored) };
  }

  const result = validatePayload(parsed);
  if (!result.payload) return { kind: "invalid", issues: result.issues, projectCount: result.projectCount, taskCount: result.taskCount, serializedBytes: byteLength(stored) };
  const serialized = serializedPayload(result.payload);
  const serializedBytes = byteLength(serialized);
  if (serializedBytes > MAX_IMPORT_BODY_BYTES) {
    return { kind: "oversized", payload: result.payload, issues: [{ code: "payload_size", message: `The serialized workspace is ${serializedBytes.toLocaleString()} bytes, above the ${MAX_IMPORT_BODY_BYTES.toLocaleString()}-byte import limit.` }], projectCount: result.payload.projects.length, taskCount: result.payload.tasks.length, serializedBytes };
  }
  const kind = result.payload.projects.length === 0 && result.payload.tasks.length === 0 ? "empty" : "ready";
  return { kind, payload: result.payload, issues: [], projectCount: result.payload.projects.length, taskCount: result.payload.tasks.length, serializedBytes };
}

function accountStorageKey(base: string, accountId?: string): string {
  return accountId ? `${base}:${accountId}` : base;
}

export function getMigrationDismissed(storage: Storage | undefined, accountId?: string): boolean {
  if (!storage) return false;
  try {
    return storage.getItem(accountStorageKey(MIGRATION_DISMISSED_SESSION_KEY, accountId)) === "1";
  } catch {
    return false;
  }
}

export function setMigrationDismissed(storage: Storage | undefined, accountIdOrDismissed: string | boolean | undefined, dismissedArgument?: boolean): void {
  if (!storage) return;
  const accountId = typeof accountIdOrDismissed === "string" ? accountIdOrDismissed : undefined;
  const dismissed = typeof accountIdOrDismissed === "boolean" ? accountIdOrDismissed : Boolean(dismissedArgument);
  const key = accountStorageKey(MIGRATION_DISMISSED_SESSION_KEY, accountId);
  try {
    if (dismissed) storage.setItem(key, "1");
    else storage.removeItem(key);
  } catch {
    // A dismissed prompt is only a convenience; storage failure must not affect the legacy payload.
  }
}

export function readMigrationMarker(storage: Storage | undefined, accountId?: string): MigrationMarker | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(accountStorageKey(MIGRATION_MARKER_KEY, accountId));
    if (!raw) return null;
    const value: unknown = JSON.parse(raw);
    if (!isRecord(value) || value.version !== 1 || typeof value.fingerprint !== "string" || typeof value.verifiedAt !== "string") return null;
    return { version: 1, fingerprint: value.fingerprint, verifiedAt: value.verifiedAt };
  } catch {
    return null;
  }
}

export function writeMigrationMarker(storage: Storage | undefined, accountIdOrFingerprint: string, fingerprintArgument?: string): { ok: boolean; warning?: string } {
  if (!storage) return { ok: false, warning: "The migration was verified, but the browser could not save its completion marker." };
  const accountId = fingerprintArgument === undefined ? undefined : accountIdOrFingerprint;
  const fingerprint = fingerprintArgument ?? accountIdOrFingerprint;
  try {
    storage.setItem(accountStorageKey(MIGRATION_MARKER_KEY, accountId), JSON.stringify({ version: 1, fingerprint, verifiedAt: new Date().toISOString() } satisfies MigrationMarker));
    return { ok: true };
  } catch {
    return { ok: false, warning: "The migration was verified, but the browser could not save its completion marker. The prompt may appear again." };
  }
}

function fallbackFingerprint(value: string): string {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `fnv1a-${(hash >>> 0).toString(16).padStart(8, "0")}`;
}

export async function fingerprintLegacyWorkspace(payload: LegacyWorkspacePayload): Promise<string> {
  const serialized = serializedPayload(payload);
  if (globalThis.crypto?.subtle) {
    const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(serialized));
    return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
  }
  return fallbackFingerprint(serialized);
}

export function importPayloadByteLength(payload: LegacyWorkspacePayload): number {
  return byteLength(serializedPayload(payload));
}

export function verifyImportedWorkspace(payload: LegacyWorkspacePayload, response: WorkspaceImportResponse, data: WorkspaceData): MigrationIssue[] {
  const issues: MigrationIssue[] = [];
  if (response.project_count !== payload.projects.length || response.task_count !== payload.tasks.length) {
    issues.push({ code: "count_mismatch", message: "The import response counts do not match the legacy workspace." });
  }
  if (data.projects.length !== payload.projects.length || data.tasks.length !== payload.tasks.length) {
    issues.push({ code: "readback_count_mismatch", message: "The database readback counts do not match the legacy workspace." });
    return issues;
  }

  const projectById = new Map(payload.projects.map((project) => [project.id, project]));
  const importedProjectIds = new Map<string, string>();
  const taskCountByProject = new Map<string, number>();
  const completedCountByProject = new Map<string, number>();
  for (const task of payload.tasks) {
    taskCountByProject.set(task.projectId, (taskCountByProject.get(task.projectId) ?? 0) + 1);
    if (task.status === "Completed") completedCountByProject.set(task.projectId, (completedCountByProject.get(task.projectId) ?? 0) + 1);
  }

  payload.projects.forEach((expected, index) => {
    const actual = data.projects[index];
    if (actual) importedProjectIds.set(expected.id, actual.id);
    const total = taskCountByProject.get(expected.id) ?? 0;
    const completed = completedCountByProject.get(expected.id) ?? 0;
    const expectedProgress = total === 0 ? 0 : Math.round((completed / total) * 100);
    if (!actual || actual.name !== expected.name || actual.description !== expected.description || actual.status !== expected.status || actual.progress !== expectedProgress) {
      issues.push({ code: "project_readback_mismatch", field: expected.id, message: "Authoritative project fields or derived progress differ after import." });
    }
  });

  payload.tasks.forEach((expected, index) => {
    const actual = data.tasks[index];
    const project = projectById.get(expected.projectId);
    if (!actual || actual.projectId !== importedProjectIds.get(expected.projectId) || actual.projectName !== project?.name || actual.title !== expected.title || actual.description !== expected.description || actual.status !== expected.status || actual.priority !== expected.priority || actual.dueDate !== expected.dueDate) {
      issues.push({ code: "task_readback_mismatch", field: expected.id, message: "Authoritative task fields, relationship, date, or derived project name differ after import." });
    }
  });
  return issues;
}
