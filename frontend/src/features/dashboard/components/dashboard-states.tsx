export function DashboardLoading() {
  return (
    <div className="mx-auto max-w-7xl animate-pulse space-y-8" aria-label="Loading dashboard">
      <div className="h-10 w-64 rounded-lg bg-slate-200" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[1, 2, 3, 4].map((item) => <div key={item} className="h-32 rounded-2xl bg-slate-200" />)}</div>
      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]"><div className="h-96 rounded-2xl bg-slate-200" /><div className="h-96 rounded-2xl bg-slate-200" /></div>
    </div>
  );
}

export function DashboardEmptyState({ title = "Nothing to show yet", description = "Your workspace will appear here once data is available." }: { title?: string; description?: string }) {
  return <div className="rounded-2xl border border-dashed border-border bg-surface-muted p-10 text-center"><p className="text-sm font-semibold text-slate-700">{title}</p><p className="mt-2 text-sm text-slate-500">{description}</p></div>;
}

export function WorkspaceErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <div className="mx-auto max-w-xl rounded-2xl border border-red-200 bg-red-50 p-8 text-center" role="alert"><p className="text-sm font-semibold text-red-900">Workspace unavailable</p><p className="mt-2 text-sm leading-6 text-red-800">{message}</p><button type="button" onClick={onRetry} className="mt-5 rounded-xl bg-red-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-600 focus-visible:ring-offset-2">Retry loading</button></div>;
}

export function WorkspaceRefreshNotice({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <div className="mx-auto mb-6 flex max-w-7xl flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm leading-5 text-amber-900 sm:flex-row sm:items-center sm:justify-between" role="status" aria-live="polite"><span>{message}</span><button type="button" onClick={onRetry} className="shrink-0 self-start font-semibold text-amber-900 underline underline-offset-2 hover:text-amber-950 sm:self-auto">Retry refresh</button></div>;
}
