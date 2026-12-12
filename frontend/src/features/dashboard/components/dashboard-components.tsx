import Link from "next/link";
import { DashboardEmptyState } from "@/features/dashboard/components/dashboard-states";
import { PriorityLabel, StatusBadge } from "@/features/workspace/components/status-badge";
import { formatDueDate } from "@/features/workspace/formatters";
import type { Project, Task } from "@/features/workspace/workspace-types";

function ArrowIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12h13M13 6l6 6-6 6" />
    </svg>
  );
}

export function SummaryCards({ projects, tasks }: { projects: Project[]; tasks: Task[] }) {
  const cards = [
    { label: "Total projects", value: projects.length, detail: "Across your workspace", color: "bg-brand-50 text-brand-700" },
    { label: "Total tasks", value: tasks.length, detail: "Across all projects", color: "bg-violet-50 text-violet-700" },
    { label: "In-progress tasks", value: tasks.filter((task) => task.status === "In progress").length, detail: "Moving forward now", color: "bg-amber-50 text-amber-700" },
    { label: "Completed tasks", value: tasks.filter((task) => task.status === "Completed").length, detail: "A little momentum", color: "bg-emerald-50 text-emerald-700" },
  ];

  return (
    <section aria-label="Workspace summary" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <article key={card.label} className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm">
          <div className={`mb-5 flex h-9 w-9 items-center justify-center rounded-xl text-lg font-semibold ${card.color}`}>{card.value}</div>
          <p className="text-sm font-medium text-slate-500">{card.label}</p>
          <p className="mt-1 text-xs text-slate-400">{card.detail}</p>
        </article>
      ))}
    </section>
  );
}

export function RecentProjects({ projects }: { projects: Project[] }) {
  const recentProjects = [...projects].reverse().slice(0, 4);

  return (
    <section className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm sm:p-6" aria-labelledby="recent-projects-title">
      <div className="mb-5 flex items-center justify-between gap-4">
        <div>
          <h2 id="recent-projects-title" className="text-base font-semibold text-slate-900">Recent projects</h2>
          <p className="mt-1 text-xs text-slate-400">Keep an eye on the work in motion.</p>
        </div>
        <Link href="/projects" className="flex items-center gap-1.5 text-xs font-semibold text-brand-700 hover:text-brand-900">
          View all <ArrowIcon />
        </Link>
      </div>

      {recentProjects.length === 0 ? (
        <DashboardEmptyState title="No projects yet" description="Projects will appear here when they are available." />
      ) : (
        <div className="space-y-3">
          {recentProjects.map((project) => (
            <Link key={project.id} href={`/projects/${project.id}`} className="group block rounded-xl border border-border/70 p-4 transition hover:border-brand-100 hover:bg-brand-50/40">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <h3 className="truncate text-sm font-semibold text-slate-800 group-hover:text-brand-900">{project.name}</h3>
                  <p className="mt-1 truncate text-xs text-slate-500">{project.description}</p>
                </div>
                <StatusBadge status={project.status} />
              </div>
              <div className="mt-4 flex items-center gap-3">
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${project.progress}%` }} />
                </div>
                <span className="w-9 text-right text-xs font-semibold text-slate-500">{project.progress}%</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

export function UpcomingTasks({ tasks }: { tasks: Task[] }) {
  const upcomingTasks = tasks
    .filter((task) => task.status !== "Completed")
    .sort((first, second) => first.dueDate.localeCompare(second.dueDate))
    .slice(0, 5);

  return (
    <section className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm sm:p-6" aria-labelledby="upcoming-tasks-title">
      <div className="mb-5">
        <h2 id="upcoming-tasks-title" className="text-base font-semibold text-slate-900">Upcoming tasks</h2>
        <p className="mt-1 text-xs text-slate-400">The next few things worth your attention.</p>
      </div>

      {upcomingTasks.length === 0 ? (
        <DashboardEmptyState title="No upcoming tasks" description="You are all caught up for now." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-left">
            <thead>
              <tr className="border-b border-border text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400">
                <th className="pb-3 pr-4 font-semibold">Task</th>
                <th className="pb-3 pr-4 font-semibold">Priority</th>
                <th className="pb-3 pr-4 font-semibold">Status</th>
                <th className="pb-3 text-right font-semibold">Due</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {upcomingTasks.map((task) => (
                <tr key={task.id} className="text-sm">
                  <td className="py-4 pr-4">
                    <p className="font-medium text-slate-800">{task.title}</p>
                    <p className="mt-1 text-xs text-slate-400">{task.projectName}</p>
                  </td>
                  <td className="py-4 pr-4"><PriorityLabel priority={task.priority} /></td>
                  <td className="py-4 pr-4"><StatusBadge status={task.status} /></td>
                  <td className="py-4 text-right text-xs font-medium text-slate-500">{formatDueDate(task.dueDate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function ProjectProgress({ projects }: { projects: Project[] }) {
  return (
    <section className="rounded-2xl border border-border/80 bg-surface p-5 shadow-sm sm:p-6" aria-labelledby="progress-title">
      <div className="mb-6">
        <h2 id="progress-title" className="text-base font-semibold text-slate-900">Project progress</h2>
        <p className="mt-1 text-xs text-slate-400">A lightweight view of momentum across projects.</p>
      </div>

      {projects.length === 0 ? (
        <DashboardEmptyState title="No progress to display" />
      ) : (
        <div className="space-y-5">
          {projects.map((project) => (
            <div key={project.id}>
              <div className="mb-2 flex items-center justify-between gap-4">
                <span className="truncate text-sm font-medium text-slate-700">{project.name}</span>
                <span className="text-xs font-semibold text-slate-500">{project.progress}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full rounded-full bg-brand-600" style={{ width: `${project.progress}%` }} />
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
