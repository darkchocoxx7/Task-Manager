"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import { useLoginForm } from "@/features/auth/use-login-form";

function EyeIcon({ hidden = false }: { hidden?: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" />
      {hidden ? <path d="m4 4 16 16" /> : <circle cx="12" cy="12" r="2.5" />}
    </svg>
  );
}

export function LoginForm() {
  const { credentials, errors, submitError, isSubmitting, isHydrated, update, submit } = useLoginForm();
  const [showPassword, setShowPassword] = useState(false);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submit();
  }

  return (
    <form method="dialog" className="mt-8 space-y-5" onSubmit={handleSubmit} noValidate>
      <p className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm leading-5 text-amber-800" role="status">
        Authentication is unavailable. Do not enter real credentials; this form does not send or store them.
      </p>
      <Input
        label="Email or username"
        name="identifier"
        type="text"
        autoComplete="username"
        placeholder="you@example.com"
        value={credentials.identifier}
        onChange={(event) => update("identifier", event.target.value)}
        error={errors.identifier}
      />
      <Input
        label="Password"
        name="password"
        type={showPassword ? "text" : "password"}
        autoComplete="current-password"
        placeholder="Enter your password"
        value={credentials.password}
        onChange={(event) => update("password", event.target.value)}
        error={errors.password}
        trailing={(
          <button
            type="button"
            onClick={() => setShowPassword((visible) => !visible)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-muted hover:text-slate-700"
            aria-label={showPassword ? "Hide password" : "Show password"}
          >
            <EyeIcon hidden={showPassword} />
          </button>
        )}
      />
      {submitError && <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm leading-5 text-amber-800">{submitError}</div>}
      <Button type="submit" loading={isSubmitting} disabled={!isHydrated} className="w-full">Sign in</Button>
    </form>
  );
}
