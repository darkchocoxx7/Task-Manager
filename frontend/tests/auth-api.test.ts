import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, apiClient, clearApiCsrfToken, setApiCsrfToken } from "../src/lib/api-client.ts";
import { authApi } from "../src/features/auth/auth-service.ts";
import { safeInternalDestination } from "../src/features/auth/auth-routing.ts";

const originalFetch = globalThis.fetch;

const loginResponse = { user: { id: "user-1", email: "person@example.com", created_at: "2026-12-15T00:00:00Z" } };

test("authentication requests include cookies but never send passwords or stale CSRF headers to public auth mutations", async () => {
  const requests: Request[] = [];
  setApiCsrfToken("csrf-token-for-test");
  globalThis.fetch = async (input, init) => {
    const request = new Request(String(input), init);
    requests.push(request);
    return { ok: true, status: request.url.endsWith("/login") ? 200 : 200, json: async () => request.url.endsWith("/login") ? loginResponse : { message: "Registration request processed. Email ownership has not been verified." } } as unknown as Response;
  };
  try {
    await authApi.login({ email: "person@example.com", password: "not-a-real-password" });
    await authApi.register({ email: "person@example.com", password: "not-a-real-password" });
    assert.equal(requests[0]?.credentials, "include");
    assert.equal(requests[0]?.headers.get("X-CSRF-Token"), null);
    assert.equal(requests[1]?.credentials, "include");
    assert.equal(requests[1]?.headers.get("X-CSRF-Token"), null);
    assert.deepEqual(await requests[0]?.json(), { email: "person@example.com", password: "not-a-real-password" });
  } finally {
    clearApiCsrfToken();
    globalThis.fetch = originalFetch;
  }
});

test("protected mutations receive only the in-memory CSRF token", async () => {
  let request: Request | undefined;
  setApiCsrfToken("csrf-token-for-test");
  globalThis.fetch = async (input, init) => {
    request = new Request(String(input), init);
    return { ok: true, status: 200, json: async () => ({ ok: true }) } as unknown as Response;
  };
  try {
    await apiClient.post("/api/v1/projects", { name: "Project" }, (body) => body);
    assert.equal(request?.credentials, "include");
    assert.equal(request?.headers.get("X-CSRF-Token"), "csrf-token-for-test");
  } finally {
    clearApiCsrfToken();
    globalThis.fetch = originalFetch;
  }
});

test("login and protected-session 401 responses remain distinguishable", async () => {
  globalThis.fetch = async (input) => {
    const isLogin = String(input).endsWith("/login");
    return { ok: false, status: 401, json: async () => ({ detail: { code: isLogin ? "AUTHENTICATION_FAILED" : "AUTHENTICATION_REQUIRED", message: isLogin ? "Invalid email or password." : "Authentication is required." } }) } as unknown as Response;
  };
  try {
    await assert.rejects(authApi.login({ email: "person@example.com", password: "not-a-real-password" }), (error: unknown) => error instanceof ApiError && error.code === "INVALID_CREDENTIALS");
    await assert.rejects(authApi.me(), (error: unknown) => error instanceof ApiError && error.code === "AUTHENTICATION_REQUIRED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("logout accepts the backend's empty 204 response", async () => {
  globalThis.fetch = async () => ({ ok: true, status: 204 } as unknown as Response);
  try {
    await authApi.logout();
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("internal return destinations reject external and protocol-relative URLs", () => {
  assert.equal(safeInternalDestination("/projects/project-1?tab=tasks"), "/projects/project-1?tab=tasks");
  assert.equal(safeInternalDestination("https://evil.example/steal"), "/dashboard");
  assert.equal(safeInternalDestination("//evil.example/steal"), "/dashboard");
  assert.equal(safeInternalDestination(null), "/dashboard");
});
