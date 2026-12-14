"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import type { TaskDraft, TaskPriority, TaskStatus } from "@/features/workspace/workspace-types";

const priorities: TaskPriority[] = ["High", "Medium", "Low"];
const statuses: TaskStatus[] = ["Todo", "In progress", "Completed"];

export function TaskForm({ initialValues, submitLabel, onSubmit, onCancel, isSubmitting = false }: { initialValues?: TaskDraft; submitLabel: string; onSubmit: (draft: TaskDraft) => void | Promise<void>; onCancel: () => void; isSubmitting?: boolean }) {
  const [values, setValues] = useState<TaskDraft>(initialValues ?? { title: "", description: "", priority: "Medium", status: "Todo", dueDate: "" });
  const [error, setError] = useState("");
  const update = (field: keyof TaskDraft, value: string) => { setValues((current) => ({ ...current, [field]: value } as TaskDraft)); setError(""); };
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (values.title.trim().length < 2) { setError("Task title must be at least 2 characters."); return; }
    if (values.description.trim().length < 5) { setError("Add a short task description of at least 5 characters."); return; }
    if (!values.dueDate) { setError("Choose a due date."); return; }
    await onSubmit({ ...values, title: values.title.trim(), description: values.description.trim() });
  }

  return <form onSubmit={submit} className="space-y-5"><Input label="Task title" name="task-title" autoFocus placeholder="e.g. Review homepage copy" value={values.title} onChange={(event) => update("title", event.target.value)} /><div className="space-y-2"><label htmlFor="task-description" className="block text-sm font-medium text-slate-700">Description</label><textarea id="task-description" name="task-description" rows={3} disabled={isSubmitting} placeholder="What needs to be done?" value={values.description} onChange={(event) => update("description", event.target.value)} className="w-full resize-y rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-600 focus:ring-4 focus:ring-brand-100 disabled:cursor-wait disabled:opacity-60" /></div><div className="grid gap-4 sm:grid-cols-2"><label className="block text-sm font-medium text-slate-700">Priority<select disabled={isSubmitting} value={values.priority} onChange={(event) => update("priority", event.target.value)} className="mt-2 min-h-11 w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100 disabled:cursor-wait disabled:opacity-60">{priorities.map((priority) => <option key={priority}>{priority}</option>)}</select></label><label className="block text-sm font-medium text-slate-700">Status<select disabled={isSubmitting} value={values.status} onChange={(event) => update("status", event.target.value)} className="mt-2 min-h-11 w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100 disabled:cursor-wait disabled:opacity-60">{statuses.map((status) => <option key={status}>{status}</option>)}</select></label></div><Input label="Due date" name="task-due-date" type="date" disabled={isSubmitting} value={values.dueDate} onChange={(event) => update("dueDate", event.target.value)} />{error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-700">{error}</p>}<div className="flex flex-col gap-3 pt-2 sm:flex-row sm:justify-end"><Button type="button" variant="secondary" onClick={onCancel} disabled={isSubmitting}>Cancel</Button><Button type="submit" loading={isSubmitting} loadingLabel="Saving...">{submitLabel}</Button></div></form>;
}
