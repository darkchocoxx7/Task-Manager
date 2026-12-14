import assert from "node:assert/strict";
import { test } from "node:test";
import { apiClient, ApiError } from "../src/lib/api-client.ts";

const originalFetch = globalThis.fetch;

function abortableResponse(signal: AbortSignal): Response {
  return {
    ok: true,
    status: 200,
    json: () => new Promise((resolve, reject) => {
      const abort = () => reject(new DOMException("The operation was aborted.", "AbortError"));
      if (signal.aborted) {
        abort();
        return;
      }
      signal.addEventListener("abort", abort, { once: true });
      setTimeout(() => resolve({ status: "ok" }), 100);
    }),
  } as unknown as Response;
}

test("classifies response-body timeout as TIMEOUT", async () => {
  globalThis.fetch = async (_input, init) => abortableResponse(init?.signal as AbortSignal);

  try {
    await assert.rejects(
      apiClient.get("/health", (body) => body, { timeoutMs: 10 }),
      (error: unknown) => error instanceof ApiError && error.code === "TIMEOUT",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("classifies response-body cancellation as CANCELLED", async () => {
  globalThis.fetch = async (_input, init) => abortableResponse(init?.signal as AbortSignal);
  const controller = new AbortController();

  try {
    const request = apiClient.get("/health", (body) => body, { signal: controller.signal, timeoutMs: 1000 });
    setTimeout(() => controller.abort(), 10);
    await assert.rejects(
      request,
      (error: unknown) => error instanceof ApiError && error.code === "CANCELLED",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("classifies malformed JSON as INVALID_RESPONSE", async () => {
  globalThis.fetch = async () => ({
    ok: true,
    status: 200,
    json: async () => {
      throw new SyntaxError("Unexpected token");
    },
  } as unknown as Response);

  try {
    await assert.rejects(
      apiClient.get("/health", (body) => body),
      (error: unknown) => error instanceof ApiError && error.code === "INVALID_RESPONSE",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("parses structured validation errors and sends JSON mutations", async () => {
  let request: Request | undefined;
  globalThis.fetch = async (input, init) => {
    request = new Request(String(input), init);
    return {
      ok: false,
      status: 422,
      json: async () => ({ detail: { code: "VALIDATION_ERROR", message: "Request validation failed.", fields: [{ field: "name", code: "too_short", message: "Name is too short." }] } }),
    } as unknown as Response;
  };

  try {
    await assert.rejects(
      apiClient.post("/api/v1/projects", { name: "x" }, (body) => body),
      (error: unknown) => error instanceof ApiError && error.code === "VALIDATION_ERROR" && error.backendCode === "VALIDATION_ERROR" && error.fields?.[0]?.field === "name",
    );
    assert.equal(request?.method, "POST");
    assert.equal(request?.headers.get("content-type"), "application/json");
    assert.deepEqual(await request?.json(), { name: "x" });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("accepts empty 204 deletion responses", async () => {
  globalThis.fetch = async () => ({ ok: true, status: 204 } as unknown as Response);
  try {
    await apiClient.delete("/api/v1/projects/project-1");
  } finally {
    globalThis.fetch = originalFetch;
  }
});
