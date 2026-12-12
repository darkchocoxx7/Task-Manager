export type ApiErrorCode = "NETWORK_ERROR" | "TIMEOUT" | "CANCELLED" | "HTTP_ERROR" | "INVALID_RESPONSE";

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status?: number;

  constructor(message: string, code: ApiErrorCode, status?: number) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

type ResponseParser<T> = (body: unknown) => T;
type ApiRequestOptions = RequestInit & { timeoutMs?: number };

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "name" in error && error.name === "AbortError";
}

async function requestJson<T>(path: string, parse: ResponseParser<T>, options: ApiRequestOptions = {}) {
  const { timeoutMs = 5000, signal: externalSignal, ...requestInit } = options;
  const controller = new AbortController();
  let abortCode: Extract<ApiErrorCode, "TIMEOUT" | "CANCELLED"> | undefined;
  const timeout = setTimeout(() => {
    abortCode = "TIMEOUT";
    controller.abort();
  }, timeoutMs);
  const abortExternal = () => {
    abortCode = "CANCELLED";
    controller.abort();
  };

  if (externalSignal?.aborted) abortExternal();
  else externalSignal?.addEventListener("abort", abortExternal, { once: true });

  try {
    const response = await fetch(`${apiBaseUrl}${path}`, { ...requestInit, signal: controller.signal, headers: { Accept: "application/json", ...requestInit.headers } });
    if (!response.ok) throw new ApiError(`Backend request failed with status ${response.status}.`, "HTTP_ERROR", response.status);

    let body: unknown;
    try {
      body = await response.json();
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) throw error;
      throw new ApiError("Backend returned an invalid JSON response.", "INVALID_RESPONSE", response.status);
    }

    try {
      return parse(body);
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError("Backend returned an unexpected response body.", "INVALID_RESPONSE", response.status);
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (isAbortError(error) || controller.signal.aborted) {
      const code = abortCode ?? "CANCELLED";
      throw new ApiError(code === "TIMEOUT" ? "Backend request timed out." : "Backend request was cancelled.", code);
    }
    throw new ApiError("Could not reach the backend API.", "NETWORK_ERROR");
  } finally {
    clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortExternal);
  }
}

export const apiClient = {
  get<T>(path: string, parse: ResponseParser<T>, options?: ApiRequestOptions) {
    return requestJson(path, parse, { ...options, method: "GET" });
  },
};
