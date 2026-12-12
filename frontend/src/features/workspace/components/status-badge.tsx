import type { ProjectStatus, TaskStatus } from "@/features/workspace/workspace-types";

const statusStyles: Record<ProjectStatus | TaskStatus, string> = {
  "On track": "bg-emerald-50 text-emerald-700",
  "At risk": "bg-amber-50 text-amber-700",
  Planning: "bg-slate-100 text-slate-600",
  "In progress": "bg-brand-50 text-brand-700",
  Todo: "bg-slate-100 text-slate-600",
  Completed: "bg-emerald-50 text-emerald-700",
};

export function StatusBadge({ status }: { status: ProjectStatus | TaskStatus }) {
  return <span className={`inline-flex min-h-6 shrink-0 items-center justify-center whitespace-nowrap rounded-full px-2.5 py-1 text-center text-[11px] font-semibold leading-4 ${statusStyles[status]}`}>{status}</span>;
}

export function PriorityLabel({ priority, muted = false }: { priority: "High" | "Medium" | "Low"; muted?: boolean }) {
  const color = muted ? "text-slate-500" : priority === "High" ? "text-red-600" : priority === "Medium" ? "text-amber-600" : "text-slate-500";
  return <span className={`text-xs font-semibold ${color}`}>{priority}</span>;
}
