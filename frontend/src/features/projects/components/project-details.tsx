"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import { DashboardEmptyState } from "@/features/dashboard/components/dashboard-states";
import { formatDueDate } from "@/features/workspace/formatters";
import { PriorityLabel, StatusBadge } from "@/features/workspace/components/status-badge";
import type { Project, Task, TaskPriority, TaskStatus } from "@/features/workspace/workspace-types";

const taskStatuses: Array<"All" | TaskStatus> = ["All", "In progress", "Todo", "Completed"];
const priorities: Array<"All" | TaskPriority> = ["All", "High", "Medium", "Low"];
const pluralLabels: Record<string, string> = { Status: "Statuses", Priority: "Priorities" };

export function ProjectDetails({ project, tasks, onEditProject, onDeleteProject, onAddTask, onEditTask, onDeleteTask, onStatusChange }: { project: Project; tasks: Task[]; onEditProject: () => void; onDeleteProject: () => void; onAddTask: () => void; onEditTask: (task: Task) => void; onDeleteTask: (task: Task) => void; onStatusChange: (task: Task, status: TaskStatus) => void }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<(typeof taskStatuses)[number]>("All");
  const [priority, setPriority] = useState<(typeof priorities)[number]>("All");
  const filteredTasks = useMemo(() => tasks.filter((task) => {
    const matchesQuery = `${task.title} ${task.projectName}`.toLowerCase().includes(query.toLowerCase().trim());
    return matchesQuery && (status === "All" || task.status === status) && (priority === "All" || task.priority === priority);
  }), [tasks, query, status, priority]);
  const completedCount = tasks.filter((task) => task.status === "Completed").length;
  const inProgressCount = tasks.filter((task) => task.status === "In progress").length;

  return <div className="mx-auto max-w-7xl space-y-8"><section className="rounded-2xl border border-border/80 bg-surface p-6 shadow-sm sm:p-8"><div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-start"><div className="max-w-2xl min-w-0"><div className="flex flex-wrap items-center gap-3"><StatusBadge status={project.status} /><span className="text-xs text-slate-400">{tasks.length} {tasks.length === 1 ? "task" : "tasks"}</span></div><h1 className="mt-4 break-words text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">{project.name}</h1><p className="mt-3 text-sm leading-7 text-slate-500">{project.description}</p></div><div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap"><Button type="button" onClick={onEditProject} variant="secondary">Edit project</Button><Button type="button" onClick={onAddTask}>Add task</Button><Button type="button" onClick={onDeleteProject} variant="danger">Delete project</Button></div></div><div className="mt-8 border-t border-border pt-6"><div className="mb-2 flex items-center justify-between text-sm"><span className="font-medium text-slate-600">Completion progress</span><span className="font-semibold text-slate-800">{project.progress}%</span></div><div className="h-3 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${project.progress}%` }} /></div></div></section><section className="grid gap-4 sm:grid-cols-3"><DetailMetric label="Total tasks" value={tasks.length} detail="In this project" /><DetailMetric label="In progress" value={inProgressCount} detail="Moving forward" /><DetailMetric label="Completed" value={completedCount} detail="Finished tasks" /></section><section className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm sm:p-6" aria-labelledby="project-tasks-title"><div className="mb-6"><h2 id="project-tasks-title" className="text-base font-semibold text-slate-900">Project tasks</h2><p className="mt-1 text-xs text-slate-400">Search, filter, and update the work belonging to this project.</p></div><div className="mb-6 grid gap-4 lg:grid-cols-[1fr_auto_auto]"><Input label="Search tasks" name="task-search" type="search" placeholder="Search task titles" value={query} onChange={(event) => setQuery(event.target.value)} /><FilterSelect label="Status" value={status} options={taskStatuses} onChange={setStatus} /><FilterSelect label="Priority" value={priority} options={priorities} onChange={setPriority} /></div>{filteredTasks.length === 0 ? <DashboardEmptyState title={tasks.length === 0 ? "No tasks in this project" : "No matching tasks"} description={tasks.length === 0 ? "Tasks will appear here when they are added." : "Try a different search or filter."} /> : <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-left"><thead><tr className="border-b border-border text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400"><th className="pb-3 pr-4 font-semibold">Task</th><th className="pb-3 pr-4 font-semibold">Priority</th><th className="pb-3 pr-4 font-semibold">Status</th><th className="pb-3 text-right font-semibold">Due date</th><th className="pb-3 pl-4 text-right font-semibold">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{filteredTasks.map((task) => { const completed = task.status === "Completed"; return <tr key={task.id} className={`text-sm ${completed ? "bg-surface-muted" : ""}`}><td className="py-4 pr-4"><p className={`font-medium ${completed ? "text-slate-500" : "text-slate-800"}`}>{task.title}</p><p className="mt-1 max-w-xs text-xs leading-5 text-slate-500">{task.description}</p></td><td className="py-4 pr-4"><PriorityLabel priority={task.priority} muted={completed} /></td><td className="py-4 pr-4"><div className="flex flex-col items-start gap-2"><StatusBadge status={task.status} /><select aria-label={`Change status for ${task.title}`} value={task.status} onChange={(event) => onStatusChange(task, event.target.value as TaskStatus)} className="min-h-9 rounded-lg border border-border bg-surface px-2 py-1 text-xs text-slate-700 outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100">{taskStatuses.slice(1).map((item) => <option key={item} value={item}>{item}</option>)}</select></div></td><td className="py-4 text-right text-xs font-medium text-slate-500">{formatDueDate(task.dueDate)}</td><td className="py-4 pl-4 text-right"><div className="flex justify-end gap-3"><button type="button" onClick={() => onEditTask(task)} className="text-xs font-semibold text-brand-700 hover:text-brand-900">Edit</button><button type="button" onClick={() => onDeleteTask(task)} className="text-xs font-semibold text-red-600 hover:text-red-700">Delete</button></div></td></tr>; })}</tbody></table></div>}</section></div>;
}

function DetailMetric({ label, value, detail }: { label: string; value: number; detail: string }) {
  return <article className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm"><p className="text-sm font-medium text-slate-500">{label}</p><p className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">{value}</p><p className="mt-1 text-xs text-slate-400">{detail}</p></article>;
}

function FilterSelect<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: readonly T[]; onChange: (value: T) => void }) {
  const pluralLabel = pluralLabels[label] ?? `${label}s`;
  return <label className="block text-sm font-medium text-slate-700">{label}<select value={value} onChange={(event) => onChange(event.target.value as T)} className="mt-2 min-h-11 w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100">{options.map((option) => <option key={option} value={option}>{option === "All" ? `All ${pluralLabel.toLowerCase()}` : option}</option>)}</select></label>;
}

export function ProjectNotFound() {
  return <DashboardEmptyState title="Project not found" description="This project does not exist in the current workspace data, or its link may be out of date." />;
}
