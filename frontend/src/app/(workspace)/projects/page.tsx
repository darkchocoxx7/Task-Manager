"use client";

import { useState } from "react";
import { Modal } from "@/components/modal";
import { useToast } from "@/components/toast-provider";
import { DashboardLoading } from "@/features/dashboard/components/dashboard-states";
import { ProjectForm } from "@/features/workspace/components/project-form";
import { useWorkspace } from "@/features/workspace/workspace-context";
import type { Project, ProjectDraft } from "@/features/workspace/workspace-types";
import { ProjectList, ProjectsHeader } from "@/features/projects/components/project-list";

export default function ProjectsPage() {
  const { data, isHydrated, createProject, updateProject } = useWorkspace();
  const { notify } = useToast();
  const [modal, setModal] = useState<"create" | "edit" | null>(null);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);

  if (!isHydrated) return <DashboardLoading />;

  function openEdit(project: Project) { setSelectedProject(project); setModal("edit"); }
  function saveProject(draft: ProjectDraft) {
    if (modal === "edit" && selectedProject) {
      updateProject(selectedProject.id, draft);
      notify(`${draft.name} was updated.`);
    } else {
      createProject(draft);
      notify(`${draft.name} was created.`);
    }
    setModal(null);
    setSelectedProject(null);
  }

  return <div className="mx-auto max-w-7xl space-y-8"><ProjectsHeader onNewProject={() => { setSelectedProject(null); setModal("create"); }} /> <ProjectList projects={data.projects} tasks={data.tasks} onEditProject={openEdit} />{modal && <Modal title={modal === "edit" ? "Edit project" : "Create a project"} description={modal === "edit" ? "Keep the project details current." : "Start a new workspace for a focused initiative."} onClose={() => { setModal(null); setSelectedProject(null); }}><ProjectForm initialValues={selectedProject ? { name: selectedProject.name, description: selectedProject.description, status: selectedProject.status } : undefined} submitLabel={modal === "edit" ? "Save changes" : "Create project"} onSubmit={saveProject} onCancel={() => { setModal(null); setSelectedProject(null); }} /></Modal>}</div>;
}
