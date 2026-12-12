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
