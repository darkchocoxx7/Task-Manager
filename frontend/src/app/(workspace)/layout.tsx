import { AppShell } from "@/components/app-shell";
import { ToastProvider } from "@/components/toast-provider";
import { WorkspaceProvider } from "@/features/workspace/workspace-context";
import { AuthGate } from "@/features/auth/auth-gate";
import { Suspense } from "react";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#f6f8fb]" />}>
      <AuthGate><ToastProvider><WorkspaceProvider><AppShell>{children}</AppShell></WorkspaceProvider></ToastProvider></AuthGate>
    </Suspense>
  );
}
