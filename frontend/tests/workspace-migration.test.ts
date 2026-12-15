import assert from "node:assert/strict";
import { test } from "node:test";
import {
  DEMO_STORAGE_KEY,
  MAX_IMPORT_BODY_BYTES,
  fingerprintLegacyWorkspace,
  getMigrationDismissed,
  importPayloadByteLength,
  readLegacyWorkspaceForMigration,
  readMigrationMarker,
  setMigrationDismissed,
  verifyImportedWorkspace,
  writeMigrationMarker,
  type LegacyWorkspacePayload,
} from "../src/features/workspace/workspace-migration.ts";

class MemoryStorage {
  private readonly values = new Map<string, string>();

  getItem(key: string) {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string) {
    this.values.set(key, value);
  }

  removeItem(key: string) {
    this.values.delete(key);
  }
}

const validPayload: LegacyWorkspacePayload = {
  projects: [
    { id: "project-one", name: "Project One", description: "A valid project description.", progress: 99, status: "Planning" },
    { id: "project-two", name: "Project Two", description: "Another valid project description.", progress: 0, status: "On track" },
  ],
  tasks: [
    { id: "task-one", title: "First task", description: "A valid task description.", projectId: "project-one", projectName: "Old project name", priority: "High", status: "Completed", dueDate: "2024-02-29" },
    { id: "task-two", title: "Second task", description: "Another valid task description.", projectId: "project-two", projectName: "Project Two", priority: "Low", status: "Todo", dueDate: "2030-01-15" },
  ],
};

function storePayload(storage: MemoryStorage, payload: unknown) {
  storage.setItem(DEMO_STORAGE_KEY, JSON.stringify(payload));
}

test("missing storage is distinct from an empty legacy workspace and does not seed data", () => {
  const storage = new MemoryStorage();
  const missing = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(missing.kind, "missing");
  assert.equal(missing.payload, undefined);

  storePayload(storage, { projects: [], tasks: [] });
  const empty = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(empty.kind, "empty");
  assert.equal(empty.projectCount, 0);
  assert.equal(empty.taskCount, 0);
});

test("valid legacy data is read without normalization or modification", async () => {
  const storage = new MemoryStorage();
  const raw = JSON.stringify(validPayload);
  storage.setItem(DEMO_STORAGE_KEY, raw);

  const inspection = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(inspection.kind, "ready");
  assert.equal(inspection.payload?.projects[0].progress, 99);
  assert.equal(inspection.payload?.tasks[0].projectName, "Old project name");
  assert.equal(storage.getItem(DEMO_STORAGE_KEY), raw);
  assert.equal(importPayloadByteLength(inspection.payload!), inspection.serializedBytes);
  assert.ok(inspection.serializedBytes < MAX_IMPORT_BODY_BYTES);
  assert.equal((await fingerprintLegacyWorkspace(inspection.payload!)).length, 64);
});

test("malformed and invalid legacy records are reported without fallback data", () => {
  const storage = new MemoryStorage();
  storage.setItem(DEMO_STORAGE_KEY, "not-json");
  assert.equal(readLegacyWorkspaceForMigration(storage as unknown as Storage).kind, "invalid");

  storePayload(storage, { projects: [{ ...validPayload.projects[0], id: "not safe/id" }], tasks: [] });
  const invalid = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(invalid.kind, "invalid");
  assert.ok(invalid.issues.some((issue) => issue.code === "invalid_record"));

  storePayload(storage, { projects: validPayload.projects, tasks: [{ ...validPayload.tasks[0], projectId: "missing" }] });
  const orphaned = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(orphaned.kind, "invalid");
  assert.ok(orphaned.issues.some((issue) => issue.code === "orphan_task"));
});

test("enforces record-count and serialized UTF-8 body limits before import", () => {
  const storage = new MemoryStorage();
  const tooManyProjects = Array.from({ length: 501 }, (_, index) => ({ ...validPayload.projects[0], id: `project-${index}` }));
  storePayload(storage, { projects: tooManyProjects, tasks: [] });
  const countLimited = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(countLimited.kind, "invalid");
  assert.ok(countLimited.issues.some((issue) => issue.code === "project_limit"));

  const oversized = {
    projects: Array.from({ length: 500 }, (_, index) => ({ ...validPayload.projects[0], id: `project-${index}`, description: "é".repeat(5_000) })),
    tasks: [],
  };
  storePayload(storage, oversized);
  const sizeLimited = readLegacyWorkspaceForMigration(storage as unknown as Storage);
  assert.equal(sizeLimited.kind, "oversized");
  assert.ok(sizeLimited.serializedBytes > MAX_IMPORT_BODY_BYTES);
  assert.ok(importPayloadByteLength(sizeLimited.payload!) > MAX_IMPORT_BODY_BYTES);
});

test("storage failures are surfaced and never mutate the legacy key", () => {
  const failingStorage = {
    getItem() {
      throw new Error("blocked");
    },
  };
  const inspection = readLegacyWorkspaceForMigration(failingStorage as unknown as Storage);
  assert.equal(inspection.kind, "unavailable");
  assert.match(inspection.issues[0]?.message ?? "", /not be read/i);
});

test("completion marker is versioned and changes with the legacy payload", async () => {
  const storage = new MemoryStorage();
  const fingerprint = await fingerprintLegacyWorkspace(validPayload);
  assert.equal(writeMigrationMarker(storage as unknown as Storage, fingerprint).ok, true);
  assert.equal(readMigrationMarker(storage as unknown as Storage)?.fingerprint, fingerprint);
  assert.equal(readMigrationMarker(storage as unknown as Storage)?.version, 1);
  assert.notEqual(await fingerprintLegacyWorkspace({ ...validPayload, projects: [{ ...validPayload.projects[0], name: "Changed" }, validPayload.projects[1]] }), fingerprint);
});

test("migration markers are isolated per authenticated account", async () => {
  const storage = new MemoryStorage();
  const fingerprint = await fingerprintLegacyWorkspace(validPayload);
  assert.equal(writeMigrationMarker(storage as unknown as Storage, "account-a", fingerprint).ok, true);
  assert.equal(readMigrationMarker(storage as unknown as Storage, "account-a")?.fingerprint, fingerprint);
  assert.equal(readMigrationMarker(storage as unknown as Storage, "account-b"), null);
  setMigrationDismissed(storage as unknown as Storage, "account-a", true);
  assert.equal(getMigrationDismissed(storage as unknown as Storage, "account-a"), true);
  assert.equal(getMigrationDismissed(storage as unknown as Storage, "account-b"), false);
});

test("dismissal is separate session state and can be reopened", () => {
  const storage = new MemoryStorage();
  assert.equal(getMigrationDismissed(storage as unknown as Storage), false);
  setMigrationDismissed(storage as unknown as Storage, true);
  assert.equal(getMigrationDismissed(storage as unknown as Storage), true);
  setMigrationDismissed(storage as unknown as Storage, false);
  assert.equal(getMigrationDismissed(storage as unknown as Storage), false);
});

test("readback verification checks authoritative fields, ordering, relationships, and derived values", async () => {
  const response = { result: "imported" as const, project_count: 2, task_count: 2 };
  const data = {
    projects: [
      { id: "server-project-one", name: "Project One", description: "A valid project description.", progress: 100, status: "Planning" as const },
      { id: "server-project-two", name: "Project Two", description: "Another valid project description.", progress: 0, status: "On track" as const },
    ],
    tasks: [
      { id: "server-task-one", title: "First task", description: "A valid task description.", projectId: "server-project-one", projectName: "Project One", priority: "High" as const, status: "Completed" as const, dueDate: "2024-02-29" },
      { id: "server-task-two", title: "Second task", description: "Another valid task description.", projectId: "server-project-two", projectName: "Project Two", priority: "Low" as const, status: "Todo" as const, dueDate: "2030-01-15" },
    ],
  };
  assert.deepEqual(verifyImportedWorkspace(validPayload, response, data), []);
  const mismatched = { ...data, projects: data.projects.map((project, index) => index === 0 ? { ...project, name: "Wrong" } : project) };
  assert.ok(verifyImportedWorkspace(validPayload, response, mismatched).some((issue) => issue.code === "project_readback_mismatch"));
});
