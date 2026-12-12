import type {
  Project,
  ProjectStatus,
  Task,
  TaskPriority,
  TaskStatus,
  WorkspaceData,
} from "./workspace-types";

const projectStatuses = new Set<ProjectStatus>(["On track", "At risk", "Planning"]);
const taskStatuses = new Set<TaskStatus>(["In progress", "Todo", "Completed"]);
const taskPriorities = new Set<TaskPriority>(["High", "Medium", "Low"]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isValidCalendarDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;

  const [year, month, day] = value.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function isProject(value: unknown): value is Project {
  return (
    isRecord(value) &&
    isNonEmptyString(value.id) &&
    isNonEmptyString(value.name) &&
    typeof value.description === "string" &&
    typeof value.progress === "number" &&
    Number.isFinite(value.progress) &&
    value.progress >= 0 &&
    value.progress <= 100 &&
    typeof value.status === "string" &&
    projectStatuses.has(value.status as ProjectStatus)
  );
}

function isTask(value: unknown): value is Task {
  return (
    isRecord(value) &&
    isNonEmptyString(value.id) &&
    isNonEmptyString(value.title) &&
    typeof value.description === "string" &&
    isNonEmptyString(value.projectId) &&
    isNonEmptyString(value.projectName) &&
    typeof value.priority === "string" &&
    taskPriorities.has(value.priority as TaskPriority) &&
    typeof value.status === "string" &&
    taskStatuses.has(value.status as TaskStatus) &&
    isValidCalendarDate(value.dueDate)
  );
}

export function validateAndNormalizeWorkspaceData(value: unknown): WorkspaceData | null {
  if (!isRecord(value) || !Array.isArray(value.projects) || !Array.isArray(value.tasks)) return null;
  if (!value.projects.every(isProject) || !value.tasks.every(isTask)) return null;

  const projects = value.projects as Project[];
  const tasks = value.tasks as Task[];
  const ids = new Set<string>();

  for (const project of projects) {
    if (ids.has(project.id)) return null;
    ids.add(project.id);
  }

  for (const task of tasks) {
    if (ids.has(task.id) || !projects.some((project) => project.id === task.projectId)) return null;
    ids.add(task.id);
  }

  const canonicalNames = new Map(projects.map((project) => [project.id, project.name]));
  return {
    projects: projects.map((project) => ({ ...project })),
    tasks: tasks.map((task) => ({ ...task, projectName: canonicalNames.get(task.projectId) as string })),
  };
}
