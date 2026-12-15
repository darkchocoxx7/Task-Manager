"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api-client";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import { useAuth } from "./auth-context";
import { developmentRegistrationVisible } from "./auth-service";

type RegistrationValues = { email: string; password: string; confirmation: string };
type RegistrationErrors = Partial<Record<keyof RegistrationValues, string>>;

function validate(values: RegistrationValues): RegistrationErrors {
  const errors: RegistrationErrors = {};
  if (!values.email.trim()) errors.email = "Enter your email address.";
  else if (!values.email.includes("@")) errors.email = "Enter a valid email address.";
  if (values.password.length < 15) errors.password = "Password must be at least 15 characters.";
  else if (values.password.length > 128) errors.password = "Password must be at most 128 characters.";
  if (values.password !== values.confirmation) errors.confirmation = "Passwords must match.";
  return errors;
}

function messageForError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "RATE_LIMITED") return "Too many registration attempts. Please wait and try again.";
    if (error.code === "FORBIDDEN") return "Registration is disabled in this environment.";
    if (["NETWORK_ERROR", "TIMEOUT", "SERVICE_UNAVAILABLE", "SERVER_ERROR"].includes(error.code)) return "The authentication service is unavailable. Check your connection and try again.";
    return error.message;
  }
  return "Registration could not be completed. Please try again.";
}

function EyeIcon({ hidden = false }: { hidden?: boolean }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" />{hidden ? <path d="m4 4 16 16" /> : <circle cx="12" cy="12" r="2.5" />}</svg>;
}

export function RegistrationForm() {
  const { status, register } = useAuth();
  const [values, setValues] = useState<RegistrationValues>({ email: "", password: "", confirmation: "" });
  const [errors, setErrors] = useState<RegistrationErrors>({});
  const [submitError, setSubmitError] = useState("");
  const [message, setMessage] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmation, setShowConfirmation] = useState(false);

  useEffect(() => {
    if (status === "authenticated" && typeof window !== "undefined") window.location.replace("/dashboard");
  }, [status]);

  if (!developmentRegistrationVisible) return <div className="mt-8 space-y-5"><div className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-3 text-sm leading-5 text-slate-700" role="status">Self-registration is not enabled in this frontend environment. Ask a trusted administrator to provision an account.</div><Link href="/login" className="inline-flex min-h-11 w-full items-center justify-center rounded-xl bg-brand-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700">Return to sign in</Link></div>;

  function update(field: keyof RegistrationValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
    setSubmitError("");
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;
    const validationErrors = validate(values);
    setErrors(validationErrors);
    setSubmitError("");
    if (Object.keys(validationErrors).length > 0) return;
    setIsSubmitting(true);
    try {
      const response = await register({ email: values.email, password: values.password });
      setMessage(response.message);
      setValues({ email: "", password: "", confirmation: "" });
    } catch (error) {
      setSubmitError(messageForError(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  if (message) return <div className="mt-8 space-y-5"><div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm leading-5 text-emerald-800" role="status"><p>{message}</p><p className="mt-2">No session was created. Sign in with the account credentials if the account is available.</p></div><Link href="/login" className="inline-flex min-h-11 w-full items-center justify-center rounded-xl bg-brand-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700">Continue to sign in</Link></div>;

  return <form className="mt-8 space-y-5" onSubmit={(event) => void submit(event)} noValidate>
    <p className="rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-3 text-sm leading-5 text-brand-900" role="note">Development registration is available only when enabled by the backend. Email ownership is not verified.</p>
    <Input label="Email" name="email" type="email" autoComplete="email" placeholder="you@example.com" value={values.email} onChange={(event) => update("email", event.target.value)} error={errors.email} />
    <Input label="Password" name="password" type={showPassword ? "text" : "password"} autoComplete="new-password" placeholder="At least 15 characters" hint="Use 15–128 characters. Spaces and Unicode are allowed." value={values.password} onChange={(event) => update("password", event.target.value)} error={errors.password} trailing={<button type="button" onClick={() => setShowPassword((visible) => !visible)} className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-muted hover:text-slate-700" aria-label={showPassword ? "Hide password" : "Show password"}><EyeIcon hidden={showPassword} /></button>} />
    <Input label="Confirm password" name="confirmation" type={showConfirmation ? "text" : "password"} autoComplete="new-password" placeholder="Re-enter your password" value={values.confirmation} onChange={(event) => update("confirmation", event.target.value)} error={errors.confirmation} trailing={<button type="button" onClick={() => setShowConfirmation((visible) => !visible)} className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-muted hover:text-slate-700" aria-label={showConfirmation ? "Hide confirmation" : "Show confirmation"}><EyeIcon hidden={showConfirmation} /></button>} />
    {submitError && <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm leading-5 text-amber-800">{submitError}</div>}
    <Button type="submit" loading={isSubmitting} loadingLabel="Creating account..." className="w-full">Create account</Button>
  </form>;
}
