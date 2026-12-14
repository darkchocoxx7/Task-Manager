import { apiClient } from "../../lib/api-client.ts";
import {
  mapProjectDraft,
  mapProjectResponse,
  mapTaskDraft,
  mapTaskResponse,
  parseProjectCollection,
  parseProjectResponse,
  parseTaskCollection,
  parseTaskResponse,
  parseWorkspaceImportResponse,
  type ApiProjectResponse,
  type ApiTaskResponse,
  type WorkspaceImportResponse,
} from "./workspace-api.ts";
import type { LegacyWorkspacePayload } from "./workspace-migration.ts";
import type { Project, ProjectDraft, Task, TaskDraft, WorkspaceData } from "./workspace-types.ts";

const PAGE_SIZE = 100;
const TASK_LOAD_CONCURRENCY = 4;
const MAX_COLLECTION_PAGES = 1000;
const REQUEST_TIMEOUT_MS = 8000;
const IMPORT_TIMEOUT_MS = 30_000;

type RequestOptions = { signal?: AbortSignal };

async function loadAllPages<T>(
  path: (offset: number) => string,
  parse: (body: unknown) => { items: T[]; total: number; limit: number; offset: number },
  options: RequestOptions,
): Promise<T[]> {
  const records: T[] = [];
  const seen = new Set<string>();
  let offset = 0;

  for (let pageNumber = 0; pageNumber < MAX_COLLECTION_PAGES; pageNumber += 1) {
    const page = await apiClient.get(path(offset), parse, { signal: options.signal, timeoutMs: REQUEST_TIMEOUT_MS });
    if (page.offset !== offset || page.limit < 1 || page.items.length > page.limit || page.items.length === 0 && offset < page.total) {
      throw new Error("The backend returned an incomplete workspace page.");
    }
    for (const item of page.items) {
      const id = typeof item === "object" && item !== null && "id" in item && typeof item.id === "string" ? item.id : undefined;
      if (!id || !seen.has(id)) {
        records.push(item);
        if (id) seen.add(id);
      }
    }
    offset += page.items.length;
    if (offset >= page.total || page.items.length === 0) return records;
  }
  throw new Error("The backend returned too many workspace pages.");
}

async function mapWithConcurrency<T>(items: T[], worker: (item: T) => Promise<void>, signal?: AbortSignal): Promise<void> {
  let nextIndex = 0;
  const workerCount = Math.min(TASK_LOAD_CONCURRENCY, items.length);
  async function runWorker() {
    while (nextIndex < items.length) {
      if (signal?.aborted) return;
      const index = nextIndex;
      nextIndex += 1;
      await worker(items[index]);
    }
  }
  await Promise.all(Array.from({ length: workerCount }, () => runWorker()));
}

function byOrder<T extends { sort_order: number; id: string }>(first: T, second: T): number {
  return first.sort_order - second.sort_order || first.id.localeCompare(second.id);
}

async function loadProjects(options: RequestOptions): Promise<ApiProjectResponse[]> {
  return loadAllPages((offset) => `/api/v1/projects?limit=${PAGE_SIZE}&offset=${offset}`, parseProjectCollection, options);
}

async function loadTasks(projectId: string, options: RequestOptions): Promise<ApiTaskResponse[]> {
  return loadAllPages((offset) => `/api/v1/projects/${encodeURIComponent(projectId)}/tasks?limit=${PAGE_SIZE}&offset=${offset}`, parseTaskCollection, options);
}

export interface ApiWorkspaceRepository {
  loadWorkspace(options?: RequestOptions): Promise<WorkspaceData>;
  createProject(draft: ProjectDraft, options?: RequestOptions): Promise<Project>;
  updateProject(id: string, draft: ProjectDraft, options?: RequestOptions): Promise<Project>;
  deleteProject(id: string, options?: RequestOptions): Promise<void>;
  createTask(projectId: string, draft: TaskDraft, options?: RequestOptions): Promise<Task>;
  updateTask(id: string, draft: TaskDraft, options?: RequestOptions): Promise<Task>;
  deleteTask(id: string, options?: RequestOptions): Promise<void>;
  importWorkspace(payload: LegacyWorkspacePayload, options?: RequestOptions): Promise<WorkspaceImportResponse>;
}

export const apiWorkspaceRepository: ApiWorkspaceRepository = {
  async loadWorkspace(options) {
    const projects = await loadProjects(options ?? {});
    const tasksByProject = new Map<string, ApiTaskResponse[]>();
    await mapWithConcurrency(projects, async (project) => {
      tasksByProject.set(project.id, await loadTasks(project.id, options ?? {}));
    }, options?.signal);
    const tasks = projects.flatMap((project) => tasksByProject.get(project.id) ?? []).sort(byOrder);
    return {
      projects: projects.sort(byOrder).map(mapProjectResponse),
      tasks: tasks.map(mapTaskResponse),
    };
  },

  async createProject(draft, options) {
    const response = await apiClient.post("/api/v1/projects", mapProjectDraft(draft), parseProjectResponse, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
    return mapProjectResponse(response);
  },

  async updateProject(id, draft, options) {
    const response = await apiClient.patch(`/api/v1/projects/${encodeURIComponent(id)}`, mapProjectDraft(draft), parseProjectResponse, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
    return mapProjectResponse(response);
  },

  async deleteProject(id, options) {
    await apiClient.delete(`/api/v1/projects/${encodeURIComponent(id)}`, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
  },

  async createTask(projectId, draft, options) {
    const response = await apiClient.post(`/api/v1/projects/${encodeURIComponent(projectId)}/tasks`, mapTaskDraft(draft), parseTaskResponse, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
    return mapTaskResponse(response);
  },

  async updateTask(id, draft, options) {
    const response = await apiClient.patch(`/api/v1/tasks/${encodeURIComponent(id)}`, mapTaskDraft(draft), parseTaskResponse, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
    return mapTaskResponse(response);
  },

  async deleteTask(id, options) {
    await apiClient.delete(`/api/v1/tasks/${encodeURIComponent(id)}`, { signal: options?.signal, timeoutMs: REQUEST_TIMEOUT_MS });
  },

  async importWorkspace(payload, options) {
    return apiClient.post("/api/v1/workspace/import", payload, parseWorkspaceImportResponse, { signal: options?.signal, timeoutMs: IMPORT_TIMEOUT_MS });
  },
};
