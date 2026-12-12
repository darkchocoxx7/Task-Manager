import assert from "node:assert/strict";
import { test } from "node:test";
import { workspaceMockData } from "../src/features/workspace/mock-data.ts";
import {
  loadWorkspaceDataResult,
  persistWorkspaceData,
  workspaceRepository,
} from "../src/features/workspace/workspace-repository.ts";
import type { WorkspaceData } from "../src/features/workspace/workspace-types.ts";

function cloneData(data: WorkspaceData): WorkspaceData {
  return JSON.parse(JSON.stringify(data)) as WorkspaceData;
}

class MemoryStorage {
  private readonly values = new Map<string, string>();

  getItem(key: string) {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string) {
    this.values.set(key, value);
  }
}

test("creates and edits projects and tasks while deriving progress", () => {
  const startingData = cloneData(workspaceMockData);
  const projectResult = workspaceRepository.createProject(startingData, {
    name: "Release planning",
    description: "Coordinate the next product release.",
    status: "Planning",
  });
  const taskResult = workspaceRepository.createTask(projectResult.data, projectResult.project.id, {
    title: "Confirm release scope",
    description: "Review the final scope with the team.",
    priority: "High",
    status: "Completed",
    dueDate: "2026-12-22",
  });

  assert.ok(taskResult);
  assert.equal(taskResult.data.projects.find((project) => project.id === projectResult.project.id)?.progress, 100);

  const edited = workspaceRepository.updateProject(taskResult.data, projectResult.project.id, {
    name: "Release planning updated",
    description: "Coordinate the next product release with the team.",
    status: "On track",
  });
  const editedTask = edited.tasks.find((task) => task.projectId === projectResult.project.id);

  assert.equal(editedTask?.projectName, "Release planning updated");
});

test("cascades project deletion and preserves priority when completing a task", () => {
  const startingData = cloneData(workspaceMockData);
  const task = startingData.tasks.find((item) => item.priority === "High" && item.status !== "Completed");
  assert.ok(task);

  const completed = workspaceRepository.updateTask(startingData, task.id, {
    title: task.title,
    description: task.description,
    priority: task.priority,
    status: "Completed",
    dueDate: task.dueDate,
  });
  const completedTask = completed.tasks.find((item) => item.id === task.id);
  assert.equal(completedTask?.priority, "High");
  assert.equal(completedTask?.status, "Completed");

  const deleted = workspaceRepository.deleteProject(completed, task.projectId);
  assert.equal(deleted.project?.id, task.projectId);
  assert.equal(deleted.data.projects.some((project) => project.id === task.projectId), false);
  assert.equal(deleted.data.tasks.some((item) => item.projectId === task.projectId), false);
});

test("round trips valid data through storage and recalculates progress", () => {
  const storage = new MemoryStorage();
  const data = cloneData(workspaceMockData);
  data.projects[0].progress = 0;
  data.tasks[0].projectName = "Stale project name";

  assert.equal(persistWorkspaceData(storage as unknown as Storage, data).ok, true);
  const result = loadWorkspaceDataResult(storage as unknown as Storage);

  assert.equal(result.storageState, "available");
  assert.equal(result.data.projects[0].progress, 50);
  assert.equal(result.data.tasks[0].projectName, result.data.projects[0].name);
});

test("rejects malformed, duplicate, and orphaned stored records", () => {
  const storage = new MemoryStorage();
  const validProject = cloneData(workspaceMockData).projects[0];
  const validTask = cloneData(workspaceMockData).tasks[0];

  storage.setItem("task-manager-v2-demo-workspace", JSON.stringify({
    projects: [validProject, { ...validProject }],
    tasks: [],
  }));
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);

  storage.setItem("task-manager-v2-demo-workspace", JSON.stringify({
    projects: [validProject],
    tasks: [{ ...validTask, projectId: "missing-project" }],
  }));
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);

  storage.setItem("task-manager-v2-demo-workspace", JSON.stringify({
    projects: [{ ...validProject, status: "Unknown" }],
    tasks: [],
  }));
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);

  storage.setItem("task-manager-v2-demo-workspace", JSON.stringify({
    projects: [validProject],
    tasks: [{ ...validTask, id: validProject.id }],
  }));
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);

  storage.setItem("task-manager-v2-demo-workspace", JSON.stringify({
    projects: [validProject],
    tasks: [{ ...validTask, dueDate: "2026-02-30" }],
  }));
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);

  storage.setItem("task-manager-v2-demo-workspace", "not-json");
  assert.match(loadWorkspaceDataResult(storage as unknown as Storage).warning ?? "", /invalid/i);
});

test("keeps in-memory data when persistence fails", () => {
  const failingStorage = {
    setItem() {
      throw new Error("quota exceeded");
    },
  };
  const result = persistWorkspaceData(failingStorage as unknown as Storage, workspaceMockData);

  assert.equal(result.ok, false);
  assert.match(result.warning ?? "", /session only/i);
});
