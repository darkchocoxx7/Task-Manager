import Link from "next/link";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

const foundationItems = [
  ["A clear starting point", "Dashboard, projects, and task views are ready."],
  ["Connected foundations", "FastAPI health connectivity is visible in the workspace."],
  ["Account-isolated data", "Projects and tasks are loaded from your private server workspace."],
];

export default function Home() {
  return (
    <main className="relative flex min-h-screen items-center overflow-hidden px-6 py-12 sm:px-10">
      <div className="pointer-events-none absolute -right-40 -top-40 h-96 w-96 rounded-full bg-amber-200/50 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-48 -left-32 h-96 w-96 rounded-full bg-sky-200/50 blur-3xl" />

      <div className="relative mx-auto w-full max-w-5xl">
        <nav className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 text-sm font-semibold tracking-tight text-slate-900">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white shadow-lg shadow-slate-900/15">✓</span>
            Task Manager
          </div>
          <span className="rounded-full border border-slate-200 bg-white/70 px-3 py-1.5 text-xs font-medium text-slate-500 backdrop-blur">Version 4 · Private workspace</span>
        </nav>

        <section className="grid gap-14 py-24 md:grid-cols-[1.1fr_0.9fr] md:items-center md:py-32">
          <div>
            <p className="mb-5 text-sm font-semibold uppercase tracking-[0.2em] text-sky-700">Make room for what matters</p>
            <h1 className="max-w-2xl text-5xl font-semibold tracking-[-0.04em] text-slate-950 sm:text-7xl">A calmer way to move work forward.</h1>
            <p className="mt-7 max-w-xl text-lg leading-8 text-slate-600">A focused workspace for organizing projects, planning tasks, and tracking progress with account-isolated server data.</p>
            <div className="mt-9 flex flex-wrap items-center gap-4">
              <Link href="/dashboard" className="rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-xl shadow-slate-900/15 transition hover:bg-slate-700">Open workspace</Link>
              <Link href="/login" className="rounded-xl border border-slate-200 bg-white/70 px-5 py-3 text-sm font-semibold text-slate-700 transition hover:border-slate-300 hover:bg-white">Log in</Link>
            </div>
          </div>

          <div className="rounded-3xl border border-white/80 bg-white/75 p-6 shadow-2xl shadow-slate-900/10 backdrop-blur-xl sm:p-8">
            <div className="mb-8 flex items-center justify-between gap-4">
              <span className="text-sm font-semibold text-slate-900">Version 4 foundation</span>
              <span className="flex items-center gap-2 text-xs font-medium text-emerald-700"><span className="h-2 w-2 rounded-full bg-emerald-500" />Ready for demo</span>
            </div>
            <div className="space-y-4">
              {foundationItems.map(([title, detail]) => (
                <div key={title} className="rounded-2xl border border-slate-100 bg-slate-50/80 p-4">
                  <p className="text-sm font-medium text-slate-800">{title}</p>
                  <p className="mt-1 text-xs text-slate-500">{detail}</p>
                </div>
              ))}
            </div>
            <p className="mt-7 border-t border-slate-100 pt-5 text-xs text-slate-400">Backend health base URL: {apiUrl}</p>
          </div>
        </section>

        <footer className="flex flex-col gap-2 border-t border-slate-200/80 pt-5 text-xs text-slate-400 sm:flex-row sm:items-center sm:justify-between">
          <span>Task Manager · A small step toward less busywork.</span>
          <span>Private server workspace · Secure session sign-in</span>
        </footer>
      </div>
    </main>
  );
}
