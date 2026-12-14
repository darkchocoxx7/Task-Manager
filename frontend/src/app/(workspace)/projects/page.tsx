"use client";

import { useState } from "react";
import { Modal } from "@/components/modal";
import { useToast } from "@/components/toast-provider";
import { DashboardLoading, WorkspaceErrorState } from "@/features/dashboard/components/dashboard-states";
import { ProjectForm } from "@/features/workspace/components/project-form";
import { useWorkspace } from "@/features/workspace/workspace-context";
import type { Project, ProjectDraft } from "@/features/workspace/workspace-types";
import { ProjectList, ProjectsHeader } from "@/features/projects/components/project-list";
import { apiErrorMessage } from "@/lib/api-client";

export default function ProjectsPage() {
  const { data, loadState, loadError, retry, createProject, updateProject, pendingMutation } = useWorkspace();
  const { notify } = useToast();
  const [modal, setModal] = useState<"create" | "edit" | null>(null);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);

  if (loadState === "loading") return <DashboardLoading />;
  if (loadState === "error") return <WorkspaceErrorState message={loadError} onRetry={retry} />;

  function openEdit(project: Project) { setSelectedProject(project); setModal("edit"); }
  async function saveProject(draft: ProjectDraft) {
    try {
      if (modal === "edit" && selectedProject) {
        await updateProject(selectedProject.id, draft);
        notify(`${draft.name} was updated.`);
      } else {
        await createProject(draft);
        notify(`${draft.name} was created.`);
      }
      setModal(null);
      setSelectedProject(null);
    } catch (error) {
      notify(apiErrorMessage(error), "error");
    }
  }

  return <div className="mx-auto max-w-7xl space-y-8"><ProjectsHeader onNewProject={() => { setSelectedProject(null); setModal("create"); }} /> <ProjectList projects={data.projects} tasks={data.tasks} onEditProject={openEdit} />{modal && <Modal title={modal === "edit" ? "Edit project" : "Create a project"} description={modal === "edit" ? "Keep the project details current." : "Start a new workspace for a focused initiative."} onClose={() => { if (!pendingMutation) { setModal(null); setSelectedProject(null); } }}><ProjectForm isSubmitting={pendingMutation === "create-project" || pendingMutation === "update-project"} initialValues={selectedProject ? { name: selectedProject.name, description: selectedProject.description, status: selectedProject.status } : undefined} submitLabel={modal === "edit" ? "Save changes" : "Create project"} onSubmit={saveProject} onCancel={() => { setModal(null); setSelectedProject(null); }} /></Modal>}</div>;
}
