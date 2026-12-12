import Link from "next/link";
import { LoginForm } from "@/features/auth/login-form";

export default function LoginPage() {
  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-background px-6 py-12">
      <div className="pointer-events-none absolute -left-32 -top-32 h-80 w-80 rounded-full bg-brand-100/70 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-40 -right-24 h-96 w-96 rounded-full bg-amber-100/70 blur-3xl" />
      <div className="relative w-full max-w-md">
        <div className="mb-8 text-center">
          <Link href="/" className="mx-auto flex w-fit items-center gap-3 text-sm font-semibold tracking-tight text-slate-900">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-900 text-white shadow-lg shadow-brand-900/15">✓</span>
            Task Manager
          </Link>
        </div>
        <div className="rounded-3xl border border-border/80 bg-surface p-8 shadow-xl shadow-slate-900/5 sm:p-10">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-700">Welcome back</p>
            <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950">Sign in to your workspace.</h1>
            <p className="mt-3 text-sm leading-6 text-slate-500">Keep your work moving with a focused place for what matters next.</p>
          </div>
          <LoginForm />
          <p className="mt-6 text-center text-xs leading-5 text-slate-400">Authentication is being prepared for a future milestone. No credentials are sent or stored yet.</p>
        </div>
        <p className="mt-6 text-center text-sm text-slate-500">Need to look around? <Link href="/dashboard" className="font-semibold text-brand-700 hover:text-brand-900">Open the preview</Link></p>
      </div>
    </main>
  );
}
