import { ApiError, apiClient, type ApiRequestOptions } from "../../lib/api-client.ts";

export type LoginCredentials = { email: string; password: string };
export type RegistrationCredentials = LoginCredentials;
export type AuthUser = { id: string; email: string; created_at: string };
export type RegistrationResponse = { message: string };
export type LoginResponse = { user: AuthUser };
export type CsrfResponse = { csrf_token: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseUser(value: unknown): AuthUser {
  if (!isRecord(value) || typeof value.id !== "string" || value.id.length === 0 || typeof value.email !== "string" || value.email.length === 0 || typeof value.created_at !== "string" || value.created_at.length === 0) {
    throw new ApiError("Backend returned an unexpected user response.", "INVALID_RESPONSE");
  }
  return { id: value.id, email: value.email, created_at: value.created_at };
}

function parseRegistrationResponse(value: unknown): RegistrationResponse {
  if (!isRecord(value) || typeof value.message !== "string" || value.message.length === 0) throw new ApiError("Backend returned an unexpected registration response.", "INVALID_RESPONSE");
  return { message: value.message };
}

function parseLoginResponse(value: unknown): LoginResponse {
  if (!isRecord(value)) throw new ApiError("Backend returned an unexpected login response.", "INVALID_RESPONSE");
  return { user: parseUser(value.user) };
}

function parseCsrfResponse(value: unknown): CsrfResponse {
  if (!isRecord(value) || typeof value.csrf_token !== "string" || value.csrf_token.length === 0 || value.csrf_token.length > 256) throw new ApiError("Backend returned an unexpected CSRF response.", "INVALID_RESPONSE");
  return { csrf_token: value.csrf_token };
}

const withTimeout = (options?: ApiRequestOptions, timeoutMs = 5_000): ApiRequestOptions => ({ ...options, timeoutMs });

export const authApi = {
  register(credentials: RegistrationCredentials, options?: ApiRequestOptions) {
    return apiClient.post("/api/v1/auth/register", credentials, parseRegistrationResponse, withTimeout({ ...options, includeCsrf: false, requestKind: "auth" }));
  },
  login(credentials: LoginCredentials, options?: ApiRequestOptions) {
    return apiClient.post("/api/v1/auth/login", credentials, parseLoginResponse, withTimeout({ ...options, includeCsrf: false, requestKind: "login" }));
  },
  logout(options?: ApiRequestOptions) {
    return apiClient.post<void>("/api/v1/auth/logout", undefined, undefined, withTimeout({ ...options, requestKind: "protected" }));
  },
  me(options?: ApiRequestOptions) {
    return apiClient.get("/api/v1/auth/me", parseUser, withTimeout({ ...options, requestKind: "protected" }));
  },
  csrf(options?: ApiRequestOptions) {
    return apiClient.get("/api/v1/auth/csrf", parseCsrfResponse, withTimeout({ ...options, requestKind: "protected" }));
  },
};

// Compatibility wrapper for callers that used the old login placeholder.
export const authenticationAvailable = true;
export const developmentRegistrationVisible = process.env.NEXT_PUBLIC_ALLOW_DEVELOPMENT_REGISTRATION === "true";
export async function authenticate(credentials: LoginCredentials): Promise<LoginResponse> {
  return authApi.login(credentials);
}
