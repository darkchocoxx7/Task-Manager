"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { getBackendHealth } from "@/features/health/health-service";

export type BackendHealthState = "checking" | "connected" | "disconnected";

export function useBackendHealth() {
  const [state, setState] = useState<BackendHealthState>("checking");
  const [errorMessage, setErrorMessage] = useState("");
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const mountedRef = useRef(true);

  const check = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = ++requestIdRef.current;
    controllerRef.current = controller;
    setState("checking");
    setErrorMessage("");
    try {
      await getBackendHealth(controller.signal);
      if (mountedRef.current && requestId === requestIdRef.current) setState("connected");
    } catch (error) {
      if (!mountedRef.current || requestId !== requestIdRef.current || (error instanceof ApiError && error.code === "CANCELLED")) return;
      setState("disconnected");
      setErrorMessage(error instanceof Error ? error.message : "Backend API is unavailable.");
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    const frame = window.requestAnimationFrame(() => { void check(); });
    return () => {
      mountedRef.current = false;
      requestIdRef.current += 1;
      window.cancelAnimationFrame(frame);
      controllerRef.current?.abort();
    };
  }, [check]);

  return { state, errorMessage, retry: check };
}
