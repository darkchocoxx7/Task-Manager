"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { BackendStatusIndicator } from "@/features/health/components/backend-status-indicator";
import { useToast } from "@/components/toast-provider";
import { WorkspaceRefreshNotice } from "@/features/dashboard/components/dashboard-states";
import { WorkspaceMigrationPrompt } from "@/features/workspace/components/workspace-migration-prompt";
import { useWorkspace } from "@/features/workspace/workspace-context";
import { useAuth } from "@/features/auth/auth-context";
import { apiErrorMessage } from "@/lib/api-client";

type IconName = "grid" | "folder" | "menu" | "close";

function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
  };

  if (name === "grid") {
    return <svg {...common}><rect x="4" y="4" width="6" height="6" rx="1" /><rect x="14" y="4" width="6" height="6" rx="1" /><rect x="4" y="14" width="6" height="6" rx="1" /><rect x="14" y="14" width="6" height="6" rx="1" /></svg>;
  }

  if (name === "folder") {
    return <svg {...common}><path d="M3.5 7.5A2.5 2.5 0 0 1 6 5h4l2 2h6.5A2.5 2.5 0 0 1 21 9.5v7A2.5 2.5 0 0 1 18.5 19h-13A2.5 2.5 0 0 1 3 16.5v-9Z" /><path d="M3.5 10h17" /></svg>;
  }

  if (name === "menu") {
    return <svg {...common}><path d="M4 7h16M4 12h16M4 17h16" /></svg>;
  }

  return <svg {...common}><path d="m6 6 12 12M18 6 6 18" /></svg>;
}

const navigation = [
  { href: "/dashboard", label: "Dashboard", icon: "grid" as const },
  { href: "/projects", label: "Projects", icon: "folder" as const },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="space-y-1" aria-label="Main navigation">
      {navigation.map((item) => {
        const active = pathname === item.href || (item.href === "/projects" && pathname.startsWith("/projects/"));

        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${active ? "bg-slate-900 text-white shadow-sm" : "text-slate-500 hover:bg-slate-100 hover:text-slate-900"}`}
          >
            <Icon name={item.icon} />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

function Sidebar({
  mobile = false,
  closeButtonRef,
  onClose,
  onRetry,
  canRetry,
  loadState,
  loadError,
  hasLegacyData,
  onReviewMigration,
}: {
  mobile?: boolean;
  closeButtonRef?: React.RefObject<HTMLButtonElement | null>;
  onClose?: () => void;
  onRetry: () => void;
  canRetry: boolean;
  loadState: "loading" | "ready" | "error";
  loadError: string;
  hasLegacyData: boolean;
  onReviewMigration: () => void;
}) {
  const persistenceMessage = loadState === "loading"
    ? "Loading the database workspace…"
    : loadState === "ready"
      ? "Changes are saved in PostgreSQL."
      : "The database workspace could not be loaded.";

  return (
    <aside className={`${mobile ? "flex" : "hidden lg:flex"} w-72 shrink-0 flex-col border-r border-slate-200/80 bg-white/80 p-5 backdrop-blur-xl`} aria-label={mobile ? "Mobile navigation" : "Sidebar navigation"}>
      <div className="flex items-center justify-between px-2 pb-10">
        <Link href="/" className="flex items-center gap-3 text-sm font-semibold tracking-tight text-slate-900" onClick={onClose}>
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-sm text-white shadow-lg shadow-slate-900/15">✓</span>
          Task Manager
        </Link>
        {mobile && (
          <button ref={closeButtonRef} type="button" onClick={onClose} className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700" aria-label="Close navigation">
            <Icon name="close" />
          </button>
        )}
      </div>

      <p className="px-3 pb-3 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">Workspace</p>
      <Navigation onNavigate={onClose} />

      <div className="mt-auto rounded-2xl border border-slate-200 bg-slate-50 p-4">
        <p className="text-xs font-semibold text-slate-700">Database workspace</p>
        <p className="mt-1 text-xs leading-5 text-slate-500">{persistenceMessage}</p>
        {loadError && <p className="mt-2 text-xs leading-5 text-amber-800" role="status">{loadError}</p>}
        <button type="button" onClick={onRetry} disabled={!canRetry} className="mt-3 text-left text-xs font-semibold text-brand-700 hover:text-brand-900 disabled:cursor-wait disabled:text-slate-400">
          {canRetry ? "Retry workspace load" : "Loading workspace…"}
        </button>
        {hasLegacyData && <button type="button" onClick={onReviewMigration} className="mt-2 block text-left text-xs font-semibold text-slate-600 underline underline-offset-2 hover:text-slate-900">Review legacy migration</button>}
      </div>
    </aside>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const mobileCloseButtonRef = useRef<HTMLButtonElement>(null);
  const wasMobileOpenRef = useRef(false);
  const { retry, loadState, loadError, refreshError, isRefreshing, migration } = useWorkspace();
  const { user, logout, isLoggingOut } = useAuth();
  const { notify } = useToast();
  const router = useRouter();
  const pathname = usePathname();
  const title = pathname.startsWith("/projects/") ? "Project" : pathname === "/projects" ? "Projects" : "Dashboard";

  useEffect(() => {
    if (mobileOpen) {
      mobileCloseButtonRef.current?.focus();
    } else if (wasMobileOpenRef.current) {
      menuButtonRef.current?.focus();
    }
    wasMobileOpenRef.current = mobileOpen;
  }, [mobileOpen]);

  function closeMobileNavigation() {
    setMobileOpen(false);
  }

  async function handleLogout() {
    if (isLoggingOut) return;
    try {
      await logout();
      router.replace("/login");
    } catch (error) {
      notify(apiErrorMessage(error), "error");
    }
  }

  return (
    <div className="flex min-h-screen bg-background text-slate-900">
      <Sidebar
        onRetry={retry}
        canRetry={loadState !== "loading"}
        loadState={loadState}
        loadError={loadError}
        hasLegacyData={migration.hasLegacyData}
        onReviewMigration={migration.open}
      />

      {mobileOpen && <div className="fixed inset-0 z-40 bg-slate-950/20 backdrop-blur-sm lg:hidden" onClick={closeMobileNavigation} aria-hidden="true" />}
      <div
        id="mobile-navigation"
        className={`${mobileOpen ? "translate-x-0" : "-translate-x-full"} fixed inset-y-0 left-0 z-50 flex transform transition-transform duration-200 lg:hidden`}
        aria-hidden={!mobileOpen}
        inert={!mobileOpen}
      >
        <Sidebar
          mobile
          closeButtonRef={mobileCloseButtonRef}
          onClose={closeMobileNavigation}
          onRetry={retry}
          canRetry={loadState !== "loading"}
          loadState={loadState}
          loadError={loadError}
          hasLegacyData={migration.hasLegacyData}
          onReviewMigration={migration.open}
        />
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-20 items-center justify-between gap-3 border-b border-slate-200/80 bg-white/70 px-5 py-3 backdrop-blur-xl sm:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              ref={menuButtonRef}
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
              aria-label="Open navigation"
              aria-expanded={mobileOpen}
              aria-controls="mobile-navigation"
            >
              <Icon name="menu" />
            </button>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-400">Workspace</p>
              <h1 className="truncate text-lg font-semibold tracking-tight text-slate-900">{title}</h1>
            </div>
          </div>

          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <BackendStatusIndicator />
            <span className="hidden max-w-48 truncate text-xs text-slate-500 sm:inline" title={user?.email}>{user?.email}</span>
            <button type="button" onClick={() => void handleLogout()} disabled={isLoggingOut} className="shrink-0 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:cursor-wait disabled:opacity-60">{isLoggingOut ? "Signing out..." : "Sign out"}</button>
          </div>
        </header>

        <main className="flex-1 px-5 py-8 sm:px-8 sm:py-10">
          <WorkspaceMigrationPrompt />
          {refreshError && <WorkspaceRefreshNotice message={isRefreshing ? "Refreshing the database workspace…" : refreshError} onRetry={retry} />}
          {children}
        </main>
      </div>
    </div>
  );
}
