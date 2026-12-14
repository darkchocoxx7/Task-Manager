import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  loading?: boolean;
  loadingLabel?: string;
};

const variants = {
  primary: "bg-brand-900 text-white shadow-sm hover:bg-brand-700 focus-visible:ring-brand-600",
  secondary: "border border-border bg-surface text-slate-700 hover:bg-surface-muted focus-visible:ring-brand-600",
  ghost: "text-slate-500 hover:bg-surface-muted hover:text-slate-900 focus-visible:ring-brand-600",
  danger: "bg-red-600 text-white shadow-sm hover:bg-red-700 focus-visible:ring-red-500",
};

export function Button({ children, variant = "primary", loading = false, loadingLabel = "Checking...", disabled, className = "", ...props }: ButtonProps) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 ${variants[variant]} ${className}`}
    >
      {loading && <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />}
      {loading ? loadingLabel : children}
    </button>
  );
}
