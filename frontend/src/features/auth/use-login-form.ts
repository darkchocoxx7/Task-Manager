"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError } from "@/lib/api-client";
import { safeInternalDestination } from "./auth-routing";
import { useAuth } from "./auth-context";
import type { LoginCredentials } from "./auth-service";

type FormErrors = Partial<Record<keyof LoginCredentials, string>>;

function validate(credentials: LoginCredentials): FormErrors {
  const errors: FormErrors = {};
  if (!credentials.email.trim()) errors.email = "Enter your email address.";
  else if (!credentials.email.includes("@")) errors.email = "Enter a valid email address.";
  if (!credentials.password) errors.password = "Enter your password.";
  else if (credentials.password.length > 128) errors.password = "Password must be at most 128 characters.";
  return errors;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "INVALID_CREDENTIALS") return "Invalid email or password.";
    if (error.code === "RATE_LIMITED") return "Too many attempts. Please wait and try again.";
    if (["NETWORK_ERROR", "TIMEOUT", "SERVICE_UNAVAILABLE", "SERVER_ERROR"].includes(error.code)) return "The authentication service is unavailable. Check your connection and try again.";
    return error.message;
  }
  return "Unable to sign in. Please try again.";
}

export function useLoginForm() {
  const router = useRouter();
  const { status, error: authError, login } = useAuth();
  const [credentials, setCredentials] = useState<LoginCredentials>({ email: "", password: "" });
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitError, setSubmitError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (status !== "authenticated") return;
    const query = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("returnTo");
    router.replace(safeInternalDestination(query));
  }, [router, status]);

  function update(field: keyof LoginCredentials, value: string) {
    setCredentials((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
    setSubmitError("");
  }

  async function submit() {
    if (isSubmitting) return;
    const validationErrors = validate(credentials);
    setErrors(validationErrors);
    setSubmitError("");
    if (Object.keys(validationErrors).length > 0) return;

    setIsSubmitting(true);
    try {
      const result = await login({ email: credentials.email, password: credentials.password });
      setCredentials((current) => ({ ...current, password: "" }));
      if (result.csrfReady) {
        const query = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("returnTo");
        router.replace(safeInternalDestination(query));
      } else {
        setSubmitError("Sign-in succeeded, but secure request setup is unavailable. Use the retry option before opening your workspace.");
      }
    } catch (error) {
      setSubmitError(errorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  return { credentials, errors, submitError: submitError || (status === "error" ? authError : ""), isSubmitting, update, submit };
}
