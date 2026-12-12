import { ApiError, apiClient } from "@/lib/api-client";

export type HealthResponse = { status: "ok" };

function parseHealth(body: unknown): HealthResponse {
  if (!body || typeof body !== "object" || !("status" in body) || body.status !== "ok") {
    throw new ApiError("Backend health response was invalid.", "INVALID_RESPONSE");
  }
  return { status: "ok" };
}

export function getBackendHealth(signal?: AbortSignal) {
  return apiClient.get<HealthResponse>("/health", parseHealth, { signal });
}
