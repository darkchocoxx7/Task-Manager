import { deriveWorkspaceData, workspaceMockData } from "./mock-data.ts";
import { DEMO_STORAGE_KEY as LEGACY_STORAGE_KEY } from "./workspace-migration.ts";
import { validateAndNormalizeWorkspaceData } from "./workspace-validation.ts";
import type { Project, ProjectDraft, Task, TaskDraft, WorkspaceData } from "./workspace-types.ts";

export interface WorkspaceRepository {
  getWorkspaceData(): WorkspaceData;
  getProjectById(data: WorkspaceData, id: string): { project: Project; tasks: Task[] } | null;
  createProject(data: WorkspaceData, draft: ProjectDraft): { data: WorkspaceData; project: Project };
  updateProject(data: WorkspaceData, id: string, draft: ProjectDraft): WorkspaceData;
  deleteProject(data: WorkspaceData, id: string): { data: WorkspaceData; project: Project | null };
  createTask(data: WorkspaceData, projectId: string, draft: TaskDraft): { data: WorkspaceData; task: Task } | null;
  updateTask(data: WorkspaceData, id: string, draft: TaskDraft): WorkspaceData;
  deleteTask(data: WorkspaceData, id: string): WorkspaceData;
}

const makeId = (prefix: string) => `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

const mockWorkspaceRepository: WorkspaceRepository = {
  getWorkspaceData() {
    return workspaceMockData;
  },
  getProjectById(data, id) {
    const project = data.projects.find((item) => item.id === id);
    return project ? { project, tasks: data.tasks.filter((task) => task.projectId === id) } : null;
  },
  createProject(data, draft) {
    const project: Project = { id: makeId("project"), ...draft, progress: 0 };
    return { data: deriveWorkspaceData({ projects: [...data.projects, project], tasks: data.tasks }), project };
  },
  updateProject(data, id, draft) {
    const projects = data.projects.map((project) => project.id === id ? { ...project, ...draft } : project);
    const tasks = data.tasks.map((task) => task.projectId === id ? { ...task, projectName: draft.name } : task);
    return deriveWorkspaceData({ projects, tasks });
  },
  deleteProject(data, id) {
    const project = data.projects.find((item) => item.id === id) ?? null;
    return { project, data: deriveWorkspaceData({ projects: data.projects.filter((item) => item.id !== id), tasks: data.tasks.filter((task) => task.projectId !== id) }) };
  },
  createTask(data, projectId, draft) {
    const project = data.projects.find((item) => item.id === projectId);
    if (!project) return null;
    const task: Task = { id: makeId("task"), ...draft, projectId, projectName: project.name };
    return { data: deriveWorkspaceData({ projects: data.projects, tasks: [...data.tasks, task] }), task };
  },
  updateTask(data, id, draft) {
    const tasks = data.tasks.map((task) => task.id === id ? { ...task, ...draft } : task);
    return deriveWorkspaceData({ projects: data.projects, tasks });
  },
  deleteTask(data, id) {
    return deriveWorkspaceData({ projects: data.projects, tasks: data.tasks.filter((task) => task.id !== id) });
  },
};

export const workspaceRepository = mockWorkspaceRepository;

export const DEMO_STORAGE_KEY = LEGACY_STORAGE_KEY;

export type WorkspaceStorageState = "available" | "unavailable";

export interface WorkspaceLoadResult {
  data: WorkspaceData;
  storageState: WorkspaceStorageState;
  warning?: string;
}

export interface WorkspacePersistenceResult {
  ok: boolean;
  warning?: string;
}

export function getBrowserStorage(): Storage | undefined {
  try {
    if (typeof window === "undefined") return undefined;
    return window.localStorage;
  } catch {
    return undefined;
  }
}

export function loadWorkspaceData(storage: Storage | undefined): WorkspaceData {
  return loadWorkspaceDataResult(storage).data;
}

export function loadWorkspaceDataResult(storage: Storage | undefined): WorkspaceLoadResult {
  const fallback = workspaceRepository.getWorkspaceData();
  if (!storage) {
    return {
      data: fallback,
      storageState: "unavailable",
      warning: "Demo changes are kept for this session only because browser storage is unavailable.",
    };
  }

  let stored: string | null;
  try {
    stored = storage.getItem(DEMO_STORAGE_KEY);
  } catch {
    return {
      data: fallback,
      storageState: "unavailable",
      warning: "Demo changes could not be read from browser storage and may not survive refresh.",
    };
  }

  if (!stored) return { data: fallback, storageState: "available" };

  let parsed: unknown;
  try {
    parsed = JSON.parse(stored);
  } catch {
    return {
      data: fallback,
      storageState: "available",
      warning: "Stored demo data was invalid, so the starting workspace was loaded instead.",
    };
  }

  const validated = validateAndNormalizeWorkspaceData(parsed);
  if (!validated) {
    return {
      data: fallback,
      storageState: "available",
      warning: "Stored demo data was invalid, so the starting workspace was loaded instead.",
    };
  }

  return { data: deriveWorkspaceData(validated), storageState: "available" };
}

export function persistWorkspaceData(storage: Storage | undefined, data: WorkspaceData): WorkspacePersistenceResult {
  if (!storage) {
    return {
      ok: false,
      warning: "Changes are kept for this session only because browser storage is unavailable.",
    };
  }

  try {
    storage.setItem(DEMO_STORAGE_KEY, JSON.stringify(data));
    return { ok: true };
  } catch {
    return {
      ok: false,
      warning: "Changes are kept for this session only because browser storage is unavailable or full.",
    };
  }
}
