"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

type Toast = { id: number; message: string; tone: "success" | "error" };
type ToastContextValue = { notify: (message: string, tone?: Toast["tone"]) => void };

const ToastContext = createContext<ToastContextValue | null>(null);
let nextToastId = 0;

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  useEffect(() => {
    const timer = window.setTimeout(() => onDismiss(toast.id), 4000);
    return () => window.clearTimeout(timer);
  }, [toast.id, onDismiss]);
  return <div role={toast.tone === "error" ? "alert" : "status"} className={`toast-enter pointer-events-auto flex max-w-[calc(100vw-2rem)] items-start gap-3 rounded-2xl border bg-surface px-4 py-3 text-sm shadow-xl shadow-slate-900/10 ${toast.tone === "error" ? "border-red-200 text-red-800" : "border-emerald-200 text-emerald-800"}`}><span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${toast.tone === "error" ? "bg-red-500" : "bg-emerald-500"}`} aria-hidden="true" /><p className="min-w-0 flex-1 leading-5">{toast.message}</p><button type="button" onClick={() => onDismiss(toast.id)} className="-mr-1 -mt-1 shrink-0 rounded-lg p-1 text-slate-400 hover:bg-surface-muted hover:text-slate-700" aria-label="Dismiss notification">×</button></div>;
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const notify = useCallback((message: string, tone: Toast["tone"] = "success") => {
    const id = nextToastId++;
    setToasts((current) => [...current.slice(-3), { id, message, tone }]);
  }, []);
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((toast) => toast.id !== id)), []);

  return <ToastContext.Provider value={{ notify }}>{children}<div className="pointer-events-none fixed inset-x-4 top-4 z-[80] flex flex-col items-end gap-3 sm:left-auto sm:max-w-sm" aria-live="polite" aria-atomic="false">{toasts.map((toast) => <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />)}</div></ToastContext.Provider>;
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside ToastProvider");
  return context;
}
