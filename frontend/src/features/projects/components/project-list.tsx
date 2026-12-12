"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Button } from "@/components/button";
import { Input } from "@/components/input";
import { DashboardEmptyState } from "@/features/dashboard/components/dashboard-states";
import { StatusBadge } from "@/features/workspace/components/status-badge";
import type { Project, ProjectDraft, ProjectStatus, Task } from "@/features/workspace/workspace-types";

const statuses: Array<"All" | ProjectStatus> = ["All", "On track", "At risk", "Planning"];

export function ProjectList({ projects, tasks, onEditProject }: { projects: Project[]; tasks: Task[]; onEditProject: (project: Project) => void }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<(typeof statuses)[number]>("All");
  const filteredProjects = useMemo(() => projects.filter((project) => {
    const matchesQuery = `${project.name} ${project.description}`.toLowerCase().includes(query.toLowerCase().trim());
    return matchesQuery && (status === "All" || project.status === status);
  }), [projects, query, status]);

  return <div className="space-y-6"><div className="flex flex-col gap-4 rounded-2xl border border-border/80 bg-surface p-4 shadow-sm sm:flex-row sm:items-end"><div className="min-w-0 flex-1"><Input label="Search projects" name="project-search" type="search" placeholder="Search by name or description" value={query} onChange={(event) => setQuery(event.target.value)} /></div><label className="block text-sm font-medium text-slate-700">Status<select value={status} onChange={(event) => setStatus(event.target.value as (typeof statuses)[number])} className="mt-2 min-h-11 w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-slate-700 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100 sm:w-44"><option value="All">All statuses</option>{statuses.slice(1).map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div>{filteredProjects.length === 0 ? <DashboardEmptyState title={projects.length === 0 ? "No projects yet" : "No matching projects"} description={projects.length === 0 ? "Projects will appear here once they are available." : "Try a different search or status filter."} /> : <div className="grid gap-5 md:grid-cols-2">{filteredProjects.map((project) => <ProjectCard key={project.id} project={project} taskCount={tasks.filter((task) => task.projectId === project.id).length} onEdit={() => onEditProject(project)} />)}</div>}</div>;
}

function ProjectCard({ project, taskCount, onEdit }: { project: Project; taskCount: number; onEdit: () => void }) {
  return <article className="group flex min-h-56 flex-col rounded-2xl border border-border/80 bg-surface p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-100 hover:shadow-md sm:p-6"><div className="flex items-start justify-between gap-3"><Link href={`/projects/${project.id}`} className="min-w-0 flex-1 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand-600 focus-visible:ring-offset-2"><h2 className="break-words text-lg font-semibold tracking-tight text-slate-900 group-hover:text-brand-900">{project.name}</h2><p className="mt-2 break-words text-sm leading-6 text-slate-500">{project.description}</p></Link><StatusBadge status={project.status} /></div><div className="mt-auto pt-7"><div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs"><span className="font-medium text-slate-500">{taskCount} {taskCount === 1 ? "task" : "tasks"}</span><span className="font-semibold text-slate-700">{project.progress}% complete</span></div><div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600" style={{ width: `${project.progress}%` }} /></div><div className="mt-4 flex justify-end"><button type="button" onClick={onEdit} className="rounded-lg px-2 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50 hover:text-brand-900" aria-label={`Edit ${project.name}`}>Edit project</button></div></div></article>;
}

export function ProjectsHeader({ onNewProject }: { onNewProject: () => void }) {
  return <section className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end"><div><p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-700">Workspace</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">Projects</h1><p className="mt-3 max-w-xl text-sm leading-6 text-slate-500">See what is moving, what needs attention, and where your team is headed.</p></div><Button type="button" onClick={onNewProject}>New project</Button></section>;
}

export type { ProjectDraft };
