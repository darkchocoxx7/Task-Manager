import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client.ts";
import { apiWorkspaceRepository } from "../src/features/workspace/workspace-api-repository.ts";
import { mapProjectDraft, mapProjectResponse, mapTaskDraft, mapTaskResponse } from "../src/features/workspace/workspace-api.ts";
import type { LegacyWorkspacePayload } from "../src/features/workspace/workspace-migration.ts";

const originalFetch = globalThis.fetch;

test("maps canonical API values to the existing display domain and back", () => {
  const project = mapProjectResponse({ id: "p-1", name: "Project", description: "Description", status: "on_track", progress: 25, sort_order: 0, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" });
  const task = mapTaskResponse({ id: "t-1", project_id: "p-1", project_name: "Project", title: "Task", description: "Description", status: "in_progress", priority: "high", due_date: "2024-02-29", sort_order: 0, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" });
  assert.deepEqual(project, { id: "p-1", name: "Project", description: "Description", progress: 25, status: "On track" });
  assert.deepEqual(task, { id: "t-1", projectId: "p-1", projectName: "Project", title: "Task", description: "Description", status: "In progress", priority: "High", dueDate: "2024-02-29" });
  assert.deepEqual(mapProjectDraft({ name: "Project", description: "Description", status: "At risk" }), { name: "Project", description: "Description", status: "at_risk" });
  assert.deepEqual(mapTaskDraft({ title: "Task", description: "Description", status: "Completed", priority: "Low", dueDate: "2024-02-29" }), { title: "Task", description: "Description", status: "completed", priority: "low", due_date: "2024-02-29" });
});

test("loads every project and nested task page with bounded concurrency and global task ordering", async () => {
  const projects = [
    { id: "p-1", name: "One", description: "One description", status: "planning", progress: 0, sort_order: 0, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" },
    { id: "p-2", name: "Two", description: "Two description", status: "at_risk", progress: 100, sort_order: 1, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" },
  ];
  const tasks = {
    "p-1": [{ id: "t-2", project_id: "p-1", project_name: "One", title: "Two", description: "Task description", status: "todo", priority: "low", due_date: "2024-01-02", sort_order: 2, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" }],
    "p-2": [{ id: "t-1", project_id: "p-2", project_name: "Two", title: "One", description: "Task description", status: "completed", priority: "high", due_date: "2024-01-01", sort_order: 1, created_at: "2026-12-13T00:00:00Z", updated_at: "2026-12-13T00:00:00Z" }],
  };
  let activeTaskRequests = 0;
  let maxTaskRequests = 0;
  globalThis.fetch = async (input) => {
    const url = String(input);
    if (url.includes("/api/v1/projects?")) return { ok: true, status: 200, json: async () => ({ items: projects, total: projects.length, limit: 100, offset: 0 }) } as unknown as Response;
    const projectId = url.includes("p-1") ? "p-1" : "p-2";
    activeTaskRequests += 1;
    maxTaskRequests = Math.max(maxTaskRequests, activeTaskRequests);
    await new Promise((resolve) => setTimeout(resolve, 5));
    activeTaskRequests -= 1;
    return { ok: true, status: 200, json: async () => ({ items: tasks[projectId], total: 1, limit: 100, offset: 0 }) } as unknown as Response;
  };
  try {
    const workspace = await apiWorkspaceRepository.loadWorkspace();
    assert.deepEqual(workspace.projects.map((project) => project.id), ["p-1", "p-2"]);
    assert.deepEqual(workspace.tasks.map((task) => task.id), ["t-1", "t-2"]);
    assert.equal(maxTaskRequests, 2);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("rejects malformed API records instead of presenting incomplete data", async () => {
  globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({ items: [{ id: "p-1" }], total: 1, limit: 100, offset: 0 }) } as unknown as Response);
  try {
    await assert.rejects(apiWorkspaceRepository.loadWorkspace(), (error: unknown) => error instanceof ApiError && error.code === "INVALID_RESPONSE");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("submits the exact legacy payload to the atomic import endpoint and parses the result", async () => {
  const payload: LegacyWorkspacePayload = { projects: [], tasks: [] };
  let request: Request | undefined;
  globalThis.fetch = async (input, init) => {
    request = new Request(String(input), init);
    return { ok: true, status: 201, json: async () => ({ result: "imported", project_count: 0, task_count: 0 }) } as unknown as Response;
  };
  try {
    const result = await apiWorkspaceRepository.importWorkspace(payload);
    assert.deepEqual(result, { result: "imported", project_count: 0, task_count: 0 });
    assert.equal(new URL(request?.url ?? "").pathname, "/api/v1/workspace/import");
    assert.deepEqual(await request?.json(), payload);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
