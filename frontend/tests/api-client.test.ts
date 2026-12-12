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
