"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, clearApiCsrfToken, setApiCsrfToken } from "@/lib/api-client";
import { authApi, type AuthUser, type LoginCredentials, type RegistrationCredentials } from "./auth-service";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "error";
type LoginResult = { user: AuthUser; csrfReady: boolean };
type AuthContextValue = {
  status: AuthStatus;
  user: AuthUser | null;
  sessionGeneration: number;
  error: string;
  csrfReady: boolean;
  isLoggingOut: boolean;
  login: (credentials: LoginCredentials) => Promise<LoginResult>;
  register: (credentials: RegistrationCredentials) => Promise<{ message: string }>;
  logout: () => Promise<void>;
  retry: () => Promise<void>;
  handleSessionExpired: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function isSessionInvalid(error: unknown): boolean {
  return error instanceof ApiError && error.code === "AUTHENTICATION_REQUIRED";
}

function isRecoverableServiceError(error: unknown): boolean {
  return error instanceof ApiError && ["NETWORK_ERROR", "TIMEOUT", "SERVICE_UNAVAILABLE", "SERVER_ERROR", "INVALID_RESPONSE"].includes(error.code);
}

function messageForAuthError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "INVALID_CREDENTIALS") return "Invalid email or password.";
    if (error.code === "RATE_LIMITED") return "Too many attempts. Please wait and try again.";
    if (error.code === "FORBIDDEN") return "This request was not accepted by the security policy.";
    return error.message;
  }
  return "The authentication service could not complete that request. Try again.";
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [sessionGeneration, setSessionGeneration] = useState(0);
  const [error, setError] = useState("");
  const [csrfReady, setCsrfReady] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const mountedRef = useRef(false);
  const operationRef = useRef(0);
  const activeControllerRef = useRef<AbortController | null>(null);
  const startedRef = useRef(false);
  const sessionChannelRef = useRef<BroadcastChannel | null>(null);

  const announceSessionChange = useCallback(() => {
    sessionChannelRef.current?.postMessage({ type: "session-changed" });
  }, []);

  const initializeCsrf = useCallback(async (controller: AbortController, operation: number): Promise<boolean> => {
    const response = await authApi.csrf({ signal: controller.signal });
    if (!mountedRef.current || operation !== operationRef.current) return false;
    setApiCsrfToken(response.csrf_token);
    setCsrfReady(true);
    return true;
  }, []);

  const restoreSession = useCallback(async (): Promise<void> => {
    const operation = ++operationRef.current;
    activeControllerRef.current?.abort();
    const controller = new AbortController();
    activeControllerRef.current = controller;
    setStatus("loading");
    setError("");
    setCsrfReady(false);
    try {
      const restoredUser = await authApi.me({ signal: controller.signal });
      if (!mountedRef.current || operation !== operationRef.current) return;
      setSessionGeneration((generation) => generation + 1);
      setUser(restoredUser);
      try {
        await initializeCsrf(controller, operation);
        if (!mountedRef.current || operation !== operationRef.current) return;
        setStatus("authenticated");
      } catch (csrfError) {
        if (!mountedRef.current || operation !== operationRef.current || controller.signal.aborted) return;
        clearApiCsrfToken();
        setCsrfReady(false);
        if (isSessionInvalid(csrfError)) {
          setUser(null);
          setSessionGeneration((generation) => generation + 1);
          setStatus("unauthenticated");
          setError("");
        } else {
          setStatus("error");
          setError(`Your session is valid, but secure request setup could not be completed. ${messageForAuthError(csrfError)}`);
        }
      }
    } catch (authError) {
      if (!mountedRef.current || operation !== operationRef.current || controller.signal.aborted) return;
      clearApiCsrfToken();
      setCsrfReady(false);
      if (isSessionInvalid(authError)) {
        setUser(null);
        setSessionGeneration((generation) => generation + 1);
        setStatus("unauthenticated");
        setError("");
      } else {
        setStatus("error");
        setError(messageForAuthError(authError));
      }
    } finally {
      if (operation === operationRef.current) activeControllerRef.current = null;
    }
  }, [initializeCsrf]);

  useEffect(() => {
    mountedRef.current = true;
    if (!startedRef.current) {
      startedRef.current = true;
      void restoreSession();
    }

    let channel: BroadcastChannel | null = null;
    if (typeof BroadcastChannel !== "undefined") {
      channel = new BroadcastChannel("task-manager-auth");
      sessionChannelRef.current = channel;
      channel.onmessage = (event) => {
        if (event.data?.type === "session-changed") void restoreSession();
      };
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") void restoreSession();
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      mountedRef.current = false;
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      channel?.close();
      if (sessionChannelRef.current === channel) sessionChannelRef.current = null;
    };
  }, [restoreSession]);

  const login = useCallback(async (credentials: LoginCredentials): Promise<LoginResult> => {
    const operation = ++operationRef.current;
    activeControllerRef.current?.abort();
    const controller = new AbortController();
    activeControllerRef.current = controller;
    setStatus("loading");
    setError("");
    setCsrfReady(false);
    clearApiCsrfToken();
    try {
      const result = await authApi.login(credentials, { signal: controller.signal });
      if (!mountedRef.current || operation !== operationRef.current) return { user: result.user, csrfReady: false };
      setSessionGeneration((generation) => generation + 1);
      setUser(result.user);
      announceSessionChange();
      try {
        const ready = await initializeCsrf(controller, operation);
        if (!mountedRef.current || operation !== operationRef.current) return { user: result.user, csrfReady: false };
        if (ready) setStatus("authenticated");
        return { user: result.user, csrfReady: ready };
      } catch (csrfError) {
        if (mountedRef.current && operation === operationRef.current && !controller.signal.aborted) {
          clearApiCsrfToken();
          setStatus("error");
          setError(`Sign-in succeeded, but secure request setup is unavailable. ${messageForAuthError(csrfError)}`);
        }
        return { user: result.user, csrfReady: false };
      }
    } catch (authError) {
      if (mountedRef.current && operation === operationRef.current && !controller.signal.aborted) {
        setUser(null);
        setStatus(isRecoverableServiceError(authError) ? "error" : "unauthenticated");
        setError(messageForAuthError(authError));
      }
      throw authError;
    } finally {
      if (operation === operationRef.current) activeControllerRef.current = null;
    }
  }, [announceSessionChange, initializeCsrf]);

  const register = useCallback(async (credentials: RegistrationCredentials) => authApi.register(credentials), []);

  const logout = useCallback(async (): Promise<void> => {
    if (isLoggingOut) return;
    ++operationRef.current;
    activeControllerRef.current?.abort();
    activeControllerRef.current = null;
    setIsLoggingOut(true);
    setError("");
    try {
      await authApi.logout();
      clearApiCsrfToken();
      setCsrfReady(false);
      setUser(null);
      setSessionGeneration((generation) => generation + 1);
      setStatus("unauthenticated");
      announceSessionChange();
    } catch (logoutError) {
      setStatus("error");
      setError(`Logout could not be confirmed. ${messageForAuthError(logoutError)}`);
      throw logoutError;
    } finally {
      setIsLoggingOut(false);
    }
  }, [announceSessionChange, isLoggingOut]);

  const handleSessionExpired = useCallback(() => { void restoreSession(); }, [restoreSession]);

  const value = useMemo<AuthContextValue>(() => ({ status, user, sessionGeneration, error, csrfReady, isLoggingOut, login, register, logout, retry: restoreSession, handleSessionExpired }), [csrfReady, error, handleSessionExpired, isLoggingOut, login, logout, register, restoreSession, sessionGeneration, status, user]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
