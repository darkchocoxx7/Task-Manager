"use client";

import { useEffect } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Button } from "@/components/button";
import { useAuth } from "./auth-context";
import { safeInternalDestination } from "./auth-routing";

function GateState({ message, action }: { message: string; action: () => void }) {
  return <main className="flex min-h-screen items-center justify-center bg-background px-6 py-12"><div className="w-full max-w-md rounded-3xl border border-border/80 bg-surface p-8 text-center shadow-xl shadow-slate-900/5"><p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-700">Task Manager</p><h1 className="mt-3 text-2xl font-semibold tracking-tight text-slate-950">Workspace unavailable</h1><p className="mt-3 text-sm leading-6 text-slate-500">{message}</p><Button type="button" className="mt-6" onClick={action}>Try again</Button></div></main>;
}

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { status, error, csrfReady, retry } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  useEffect(() => {
    if (status === "unauthenticated") {
      const query = searchParams.toString();
      const destination = safeInternalDestination(`${pathname}${query ? `?${query}` : ""}`);
      router.replace(`/login?returnTo=${encodeURIComponent(destination)}`);
    }
  }, [pathname, router, searchParams, status]);

  if (status === "loading" || status === "unauthenticated") return <main className="flex min-h-screen items-center justify-center bg-background"><p className="text-sm text-slate-500" role="status">Checking your session...</p></main>;
  if (status === "error" || !csrfReady) return <GateState message={error || "Secure request setup is still being verified."} action={() => void retry()} />;
  return <>{children}</>;
}
