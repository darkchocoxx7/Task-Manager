export type ApiErrorCode =
  | "NETWORK_ERROR"
  | "TIMEOUT"
  | "CANCELLED"
  | "HTTP_ERROR"
  | "INVALID_RESPONSE"
  | "VALIDATION_ERROR"
  | "INVALID_CREDENTIALS"
  | "AUTHENTICATION_REQUIRED"
  | "FORBIDDEN"
  | "RATE_LIMITED"
  | "NOT_FOUND"
  | "CONFLICT"
  | "SERVICE_UNAVAILABLE"
  | "SERVER_ERROR"
  | "MUTATION_PENDING";

export type ApiErrorField = { field: string; code: string; message: string };

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status?: number;
  readonly backendCode?: string;
  readonly fields?: ApiErrorField[];

  constructor(message: string, code: ApiErrorCode, status?: number, backendCode?: string, fields?: ApiErrorField[]) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.backendCode = backendCode;
    this.fields = fields;
  }
}

export function apiErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "The backend could not complete that request. Try again.";
}

type ResponseParser<T> = (body: unknown) => T;
export type ApiRequestOptions = RequestInit & {
  timeoutMs?: number;
  includeCsrf?: boolean;
  requestKind?: "public" | "login" | "protected" | "auth";
};

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
let csrfToken: string | null = null;

export function setApiCsrfToken(token: string): void {
  csrfToken = token;
}

export function clearApiCsrfToken(): void {
  csrfToken = null;
}

export function hasApiCsrfToken(): boolean {
  return csrfToken !== null;
}

function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "name" in error && error.name === "AbortError";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function statusCodeFor(status: number, backendCode?: string, requestKind?: ApiRequestOptions["requestKind"]): ApiErrorCode {
  if (backendCode === "AUTHENTICATION_FAILED" || (status === 401 && requestKind === "login")) return "INVALID_CREDENTIALS";
  if (backendCode === "AUTHENTICATION_REQUIRED" || status === 401) return "AUTHENTICATION_REQUIRED";
  if (status === 403) return "FORBIDDEN";
  if (status === 429) return "RATE_LIMITED";
  if (status === 404) return "NOT_FOUND";
  if (status === 409) return "CONFLICT";
  if (status === 422) return "VALIDATION_ERROR";
  if (status === 503) return "SERVICE_UNAVAILABLE";
  if (status >= 500) return "SERVER_ERROR";
  return "HTTP_ERROR";
}

function parseHttpError(status: number, body: unknown, requestKind?: ApiRequestOptions["requestKind"]): ApiError {
  const detail = isRecord(body) && isRecord(body.detail) ? body.detail : undefined;
  const backendCode = detail && typeof detail.code === "string" ? detail.code : undefined;
  const fields = detail && Array.isArray(detail.fields)
    ? detail.fields.filter((field): field is ApiErrorField => isRecord(field) && typeof field.field === "string" && typeof field.code === "string" && typeof field.message === "string")
    : undefined;
  const message = detail && typeof detail.message === "string"
    ? detail.message
    : status === 503
      ? "The backend is unavailable right now."
      : status >= 500
        ? "The backend could not complete that request."
        : "The request could not be completed.";
  return new ApiError(message, statusCodeFor(status, backendCode, requestKind), status, backendCode, fields);
}

async function requestJson<T>(path: string, parse?: ResponseParser<T>, options: ApiRequestOptions = {}): Promise<T> {
  const { timeoutMs = 5000, signal: externalSignal, includeCsrf, requestKind = "public", ...requestInit } = options;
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
    if (!path.startsWith("/") || path.startsWith("//")) {
      throw new ApiError("API requests must use a relative path.", "INVALID_RESPONSE");
    }
    let requestUrl: string;
    try {
      const base = new URL(apiBaseUrl);
      const resolved = new URL(path, base);
      if (resolved.origin !== base.origin) throw new Error("API path escaped the configured origin.");
      requestUrl = resolved.toString();
    } catch {
      throw new ApiError("The configured backend URL is invalid.", "SERVICE_UNAVAILABLE");
    }
    const headers = new Headers(requestInit.headers);
    headers.set("Accept", "application/json");
    if (requestInit.body !== undefined && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    const method = (requestInit.method ?? "GET").toUpperCase();
    if (includeCsrf !== false && !["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
    const response = await fetch(requestUrl, { ...requestInit, credentials: "include", signal: controller.signal, headers });

    let body: unknown;
    try {
      body = response.status === 204 ? undefined : await response.json();
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) throw error;
      if (!response.ok) throw parseHttpError(response.status, undefined, requestKind);
      throw new ApiError("Backend returned an invalid JSON response.", "INVALID_RESPONSE", response.status);
    }

    if (!response.ok) throw parseHttpError(response.status, body, requestKind);
    if (!parse) return body as T;
    if (response.status === 204) return undefined as T;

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
  post<T>(path: string, body: unknown, parse: ResponseParser<T> | undefined, options?: ApiRequestOptions) {
    return requestJson(path, parse, { ...options, method: "POST", body: JSON.stringify(body) });
  },
  patch<T>(path: string, body: unknown, parse: ResponseParser<T>, options?: ApiRequestOptions) {
    return requestJson(path, parse, { ...options, method: "PATCH", body: JSON.stringify(body) });
  },
  delete(path: string, options?: ApiRequestOptions) {
    return requestJson<void>(path, undefined, { ...options, method: "DELETE" });
  },
};
