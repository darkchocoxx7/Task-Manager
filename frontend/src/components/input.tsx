import type { InputHTMLAttributes, ReactNode } from "react";

type InputProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  error?: string;
  hint?: string;
  trailing?: ReactNode;
};

export function Input({ label, error, hint, trailing, id, className = "", ...props }: InputProps) {
  const inputId = id ?? props.name;
  const describedBy = error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined;

  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-sm font-medium text-slate-700">{label}</label>
      <div className="relative">
        <input
          {...props}
          id={inputId}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          className={`min-h-11 w-full rounded-xl border bg-surface px-3.5 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 ${error ? "border-red-300 pr-12 focus:border-red-500 focus:ring-4 focus:ring-red-100" : "border-border focus:border-brand-600 focus:ring-4 focus:ring-brand-100"} ${trailing ? "pr-12" : ""} ${className}`}
        />
        {trailing && <div className="absolute inset-y-0 right-2 flex items-center">{trailing}</div>}
      </div>
      {error && <p id={`${inputId}-error`} className="text-xs font-medium text-red-600">{error}</p>}
      {!error && hint && <p id={`${inputId}-hint`} className="text-xs text-slate-400">{hint}</p>}
    </div>
  );
}
