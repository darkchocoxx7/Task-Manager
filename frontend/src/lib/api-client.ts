export type ApiErrorCode =
  | "NETWORK_ERROR"
  | "TIMEOUT"
  | "CANCELLED"
  | "HTTP_ERROR"
  | "INVALID_RESPONSE"
  | "VALIDATION_ERROR"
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
type ApiRequestOptions = RequestInit & { timeoutMs?: number };

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "name" in error && error.name === "AbortError";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function statusCodeFor(status: number): ApiErrorCode {
  if (status === 404) return "NOT_FOUND";
  if (status === 409) return "CONFLICT";
  if (status === 422) return "VALIDATION_ERROR";
  if (status === 503) return "SERVICE_UNAVAILABLE";
  if (status >= 500) return "SERVER_ERROR";
  return "HTTP_ERROR";
}

function parseHttpError(status: number, body: unknown): ApiError {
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
  return new ApiError(message, statusCodeFor(status), status, backendCode, fields);
}

async function requestJson<T>(path: string, parse?: ResponseParser<T>, options: ApiRequestOptions = {}): Promise<T> {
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
    const headers = new Headers(requestInit.headers);
    headers.set("Accept", "application/json");
    if (requestInit.body !== undefined && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    const response = await fetch(`${apiBaseUrl}${path}`, { ...requestInit, signal: controller.signal, headers });

    let body: unknown;
    try {
      body = response.status === 204 ? undefined : await response.json();
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) throw error;
      if (!response.ok) throw parseHttpError(response.status, undefined);
      throw new ApiError("Backend returned an invalid JSON response.", "INVALID_RESPONSE", response.status);
    }

    if (!response.ok) throw parseHttpError(response.status, body);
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
  post<T>(path: string, body: unknown, parse: ResponseParser<T>, options?: ApiRequestOptions) {
    return requestJson(path, parse, { ...options, method: "POST", body: JSON.stringify(body) });
  },
  patch<T>(path: string, body: unknown, parse: ResponseParser<T>, options?: ApiRequestOptions) {
    return requestJson(path, parse, { ...options, method: "PATCH", body: JSON.stringify(body) });
  },
  delete(path: string, options?: ApiRequestOptions) {
    return requestJson<void>(path, undefined, { ...options, method: "DELETE" });
  },
};
