"use client";

import { useState, useSyncExternalStore } from "react";
import { authenticate, authenticationAvailable, type LoginCredentials } from "@/features/auth/auth-service";

type FormErrors = Partial<Record<keyof LoginCredentials, string>>;

const noSubscribe = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

function validate(credentials: LoginCredentials): FormErrors {
  const errors: FormErrors = {};
  if (!credentials.identifier.trim()) errors.identifier = "Enter your email or username.";
  if (!credentials.password) errors.password = "Enter your password.";
  else if (credentials.password.length < 8) errors.password = "Password must be at least 8 characters.";
  return errors;
}

export function useLoginForm() {
  const [credentials, setCredentials] = useState<LoginCredentials>({ identifier: "", password: "" });
  const [errors, setErrors] = useState<FormErrors>({});
  const [submitError, setSubmitError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isHydrated = useSyncExternalStore(noSubscribe, getClientSnapshot, getServerSnapshot);

  function update(field: keyof LoginCredentials, value: string) {
    setCredentials((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
    setSubmitError("");
  }

  async function submit() {
    if (!isHydrated) return;

    const validationErrors = validate(credentials);
    setErrors(validationErrors);
    setSubmitError("");
    if (Object.keys(validationErrors).length > 0) return;

    setIsSubmitting(true);
    try {
      if (!authenticationAvailable) {
        setSubmitError("Login is not available yet. The FastAPI backend does not provide an authentication endpoint.");
        return;
      }
      await authenticate(credentials);
    } catch (error) {
      setSubmitError(error instanceof Error ? error.message : "Unable to sign in. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return { credentials, errors, submitError, isSubmitting, isHydrated, update, submit };
}
