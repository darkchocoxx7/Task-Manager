"use client";

import { useBackendHealth } from "@/features/health/use-backend-health";

const labels = { checking: "Checking backend", connected: "Backend connected", disconnected: "Backend unavailable" };
const dotStyles = { checking: "bg-amber-400", connected: "bg-emerald-500", disconnected: "bg-red-500" };

export function BackendStatusIndicator() {
  const { state, errorMessage, retry } = useBackendHealth();
  const isChecking = state === "checking";
  return (
    <div
      className="flex min-w-0 items-center gap-1.5"
      title="Backend API connectivity only. Authentication and database availability are not checked."
      aria-label="Backend API connectivity"
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${dotStyles[state]} ${isChecking ? "animate-pulse" : ""}`} aria-hidden="true" />
      <span className="max-w-[9rem] truncate text-[11px] font-medium text-slate-500 sm:max-w-none sm:text-xs">{labels[state]}</span>
      {state === "disconnected" && (
        <button
          type="button"
          onClick={() => void retry()}
          disabled={isChecking}
          className="shrink-0 rounded-lg px-1.5 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50 hover:text-brand-900 disabled:cursor-wait disabled:opacity-50"
          aria-label="Retry backend API connection"
        >
          Retry
        </button>
      )}
      <span className="sr-only" role="status" aria-live="polite">
        {state === "disconnected" ? `Backend API disconnected. ${errorMessage}` : labels[state]}
      </span>
    </div>
  );
}
