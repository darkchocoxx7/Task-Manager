"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import type { ProjectDraft, ProjectStatus } from "@/features/workspace/workspace-types";

const statuses: ProjectStatus[] = ["On track", "At risk", "Planning"];

export function ProjectForm({ initialValues, submitLabel, onSubmit, onCancel, isSubmitting = false }: { initialValues?: ProjectDraft; submitLabel: string; onSubmit: (draft: ProjectDraft) => void | Promise<void>; onCancel: () => void; isSubmitting?: boolean }) {
  const [values, setValues] = useState<ProjectDraft>(initialValues ?? { name: "", description: "", status: "Planning" });
  const [error, setError] = useState("");
  const update = (field: keyof ProjectDraft, value: string) => { setValues((current) => ({ ...current, [field]: value })); setError(""); };
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (values.name.trim().length < 2) { setError("Project name must be at least 2 characters."); return; }
    if (values.description.trim().length < 10) { setError("Add a short description of at least 10 characters."); return; }
    await onSubmit({ ...values, name: values.name.trim(), description: values.description.trim() });
  }

  return <form onSubmit={submit} className="space-y-5"><Input label="Project name" name="project-name" autoFocus placeholder="e.g. Website refresh" value={values.name} onChange={(event) => update("name", event.target.value)} /><div className="space-y-2"><label htmlFor="project-description" className="block text-sm font-medium text-slate-700">Description</label><textarea id="project-description" name="project-description" rows={4} disabled={isSubmitting} placeholder="What is this project helping you accomplish?" value={values.description} onChange={(event) => update("description", event.target.value)} className="w-full resize-y rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-600 focus:ring-4 focus:ring-brand-100 disabled:cursor-wait disabled:opacity-60" /></div><label className="block text-sm font-medium text-slate-700">Status<select disabled={isSubmitting} value={values.status} onChange={(event) => update("status", event.target.value)} className="mt-2 min-h-11 w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100 disabled:cursor-wait disabled:opacity-60">{statuses.map((status) => <option key={status}>{status}</option>)}</select></label>{error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-700">{error}</p>}<div className="flex flex-col gap-3 pt-2 sm:flex-row sm:justify-end"><Button type="button" variant="secondary" onClick={onCancel} disabled={isSubmitting}>Cancel</Button><Button type="submit" loading={isSubmitting} loadingLabel="Saving...">{submitLabel}</Button></div></form>;
}
