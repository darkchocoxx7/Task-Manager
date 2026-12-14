"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { Modal } from "@/components/modal";
import { useToast } from "@/components/toast-provider";
import { DashboardLoading, WorkspaceErrorState } from "@/features/dashboard/components/dashboard-states";
import { ProjectProgress, RecentProjects, SummaryCards, UpcomingTasks } from "@/features/dashboard/components/dashboard-components";
import { ProjectForm } from "@/features/workspace/components/project-form";
import { useWorkspace } from "@/features/workspace/workspace-context";
import type { ProjectDraft } from "@/features/workspace/workspace-types";
import { apiErrorMessage } from "@/lib/api-client";

export default function DashboardPage() {
  const { data, loadState, loadError, retry, createProject, pendingMutation } = useWorkspace();
  const { notify } = useToast();
  const [isProjectModalOpen, setProjectModalOpen] = useState(false);

  if (loadState === "loading") return <DashboardLoading />;
  if (loadState === "error") return <WorkspaceErrorState message={loadError} onRetry={retry} />;

  async function handleCreateProject(draft: ProjectDraft) {
    try {
      const project = await createProject(draft);
      setProjectModalOpen(false);
      notify(`${project.name} was created.`);
    } catch (error) {
      notify(apiErrorMessage(error), "error");
    }
  }

  return <div className="mx-auto max-w-7xl space-y-8">
    <section className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end"><div><p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-700">Workspace overview</p><h2 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">Here is your workspace.</h2><p className="mt-3 max-w-xl text-sm leading-6 text-slate-500">A simple overview of your projects and the work that needs attention next.</p></div><Button type="button" onClick={() => setProjectModalOpen(true)}>New project</Button></section>
    <SummaryCards projects={data.projects} tasks={data.tasks} />
    <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]"><RecentProjects projects={data.projects} /><ProjectProgress projects={data.projects} /></div>
    <UpcomingTasks tasks={data.tasks} />
    {isProjectModalOpen && <Modal title="Create a project" description="Start a new workspace for a focused initiative." onClose={() => { if (pendingMutation !== "create-project") setProjectModalOpen(false); }}><ProjectForm isSubmitting={pendingMutation === "create-project"} submitLabel="Create project" onSubmit={handleCreateProject} onCancel={() => setProjectModalOpen(false)} /></Modal>}
  </div>;
}
