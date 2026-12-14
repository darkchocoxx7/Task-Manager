import { ApiError } from "../../lib/api-client.ts";
import type { WorkspaceImportResponse } from "./workspace-migration.ts";
import type { Project, ProjectDraft, ProjectStatus, Task, TaskDraft, TaskPriority, TaskStatus } from "./workspace-types.ts";

export type { LegacyWorkspacePayload, WorkspaceImportResponse } from "./workspace-migration.ts";

export type ApiProjectStatus = "on_track" | "at_risk" | "planning";
export type ApiTaskStatus = "todo" | "in_progress" | "completed";
export type ApiTaskPriority = "low" | "medium" | "high";

export interface ApiProjectResponse {
  id: string;
  name: string;
  description: string;
  status: ApiProjectStatus;
  progress: number;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface ApiTaskResponse {
  id: string;
  project_id: string;
  project_name: string;
  title: string;
  description: string;
  status: ApiTaskStatus;
  priority: ApiTaskPriority;
  due_date: string;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface ApiCollection<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiProjectCreateRequest {
  name: string;
  description: string;
  status: ApiProjectStatus;
}

export type ApiProjectUpdateRequest = Partial<ApiProjectCreateRequest>;

export interface ApiTaskCreateRequest {
  title: string;
  description: string;
  status: ApiTaskStatus;
  priority: ApiTaskPriority;
  due_date: string;
}

export type ApiTaskUpdateRequest = Partial<ApiTaskCreateRequest>;

const projectStatuses = new Set<ApiProjectStatus>(["on_track", "at_risk", "planning"]);
const taskStatuses = new Set<ApiTaskStatus>(["todo", "in_progress", "completed"]);
const taskPriorities = new Set<ApiTaskPriority>(["low", "medium", "high"]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function isNonNegativeInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0;
}

function isDate(value: unknown): value is string {
  if (!isString(value) || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function invalidResponse(): never {
  throw new ApiError("Backend returned an unexpected workspace response.", "INVALID_RESPONSE");
}

function parseProject(value: unknown): ApiProjectResponse {
  if (!isRecord(value) || !isString(value.id) || !isString(value.name) || !isString(value.description) || !isString(value.status) || !projectStatuses.has(value.status as ApiProjectStatus) || typeof value.progress !== "number" || !Number.isInteger(value.progress) || value.progress < 0 || value.progress > 100 || !Number.isInteger(value.sort_order) || !isString(value.created_at) || !isString(value.updated_at)) invalidResponse();
  return value as unknown as ApiProjectResponse;
}

function parseTask(value: unknown): ApiTaskResponse {
  if (!isRecord(value) || !isString(value.id) || !isString(value.project_id) || !isString(value.project_name) || !isString(value.title) || !isString(value.description) || !isString(value.status) || !taskStatuses.has(value.status as ApiTaskStatus) || !isString(value.priority) || !taskPriorities.has(value.priority as ApiTaskPriority) || !isDate(value.due_date) || !Number.isInteger(value.sort_order) || !isString(value.created_at) || !isString(value.updated_at)) invalidResponse();
  return value as unknown as ApiTaskResponse;
}

export function parseProjectCollection(value: unknown): ApiCollection<ApiProjectResponse> {
  if (!isRecord(value) || !Array.isArray(value.items) || typeof value.total !== "number" || !Number.isInteger(value.total) || typeof value.limit !== "number" || !Number.isInteger(value.limit) || typeof value.offset !== "number" || !Number.isInteger(value.offset)) invalidResponse();
  return { items: value.items.map(parseProject), total: value.total, limit: value.limit, offset: value.offset };
}

export function parseTaskCollection(value: unknown): ApiCollection<ApiTaskResponse> {
  if (!isRecord(value) || !Array.isArray(value.items) || typeof value.total !== "number" || !Number.isInteger(value.total) || typeof value.limit !== "number" || !Number.isInteger(value.limit) || typeof value.offset !== "number" || !Number.isInteger(value.offset)) invalidResponse();
  return { items: value.items.map(parseTask), total: value.total, limit: value.limit, offset: value.offset };
}

export function parseWorkspaceImportResponse(value: unknown): WorkspaceImportResponse {
  if (!isRecord(value) || (value.result !== "imported" && value.result !== "already_imported") || !isNonNegativeInteger(value.project_count) || !isNonNegativeInteger(value.task_count)) {
    throw new ApiError("Backend returned an unexpected import response.", "INVALID_RESPONSE");
  }
  return {
    result: value.result,
    project_count: value.project_count,
    task_count: value.task_count,
  };
}

export const parseProjectResponse = parseProject;
export const parseTaskResponse = parseTask;

const projectStatusToApi: Record<ProjectStatus, ApiProjectStatus> = { "On track": "on_track", "At risk": "at_risk", Planning: "planning" };
const projectStatusFromApi: Record<ApiProjectStatus, ProjectStatus> = { on_track: "On track", at_risk: "At risk", planning: "Planning" };
const taskStatusToApi: Record<TaskStatus, ApiTaskStatus> = { Todo: "todo", "In progress": "in_progress", Completed: "completed" };
const taskStatusFromApi: Record<ApiTaskStatus, TaskStatus> = { todo: "Todo", in_progress: "In progress", completed: "Completed" };
const priorityToApi: Record<TaskPriority, ApiTaskPriority> = { Low: "low", Medium: "medium", High: "high" };
const priorityFromApi: Record<ApiTaskPriority, TaskPriority> = { low: "Low", medium: "Medium", high: "High" };

export function mapProjectResponse(project: ApiProjectResponse): Project {
  return { id: project.id, name: project.name, description: project.description, progress: project.progress, status: projectStatusFromApi[project.status] };
}

export function mapTaskResponse(task: ApiTaskResponse): Task {
  return { id: task.id, title: task.title, description: task.description, projectId: task.project_id, projectName: task.project_name, priority: priorityFromApi[task.priority], status: taskStatusFromApi[task.status], dueDate: task.due_date };
}

export function mapProjectDraft(draft: ProjectDraft): ApiProjectCreateRequest {
  return { name: draft.name, description: draft.description, status: projectStatusToApi[draft.status] };
}

export function mapTaskDraft(draft: TaskDraft): ApiTaskCreateRequest {
  return { title: draft.title, description: draft.description, status: taskStatusToApi[draft.status], priority: priorityToApi[draft.priority], due_date: draft.dueDate };
}
