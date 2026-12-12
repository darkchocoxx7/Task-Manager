export type ProjectStatus = "On track" | "At risk" | "Planning";
export type TaskPriority = "High" | "Medium" | "Low";
export type TaskStatus = "In progress" | "Todo" | "Completed";

export interface Project {
  id: string;
  name: string;
  description: string;
  progress: number;
  status: ProjectStatus;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  projectId: string;
  projectName: string;
  priority: TaskPriority;
  status: TaskStatus;
  dueDate: string;
}

export interface WorkspaceData {
  projects: Project[];
  tasks: Task[];
}

export type ProjectDraft = Pick<Project, "name" | "description" | "status">;
export type TaskDraft = Pick<Task, "title" | "description" | "priority" | "status" | "dueDate">;
