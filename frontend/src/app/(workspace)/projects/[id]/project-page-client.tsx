"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { Modal } from "@/components/modal";
import { useToast } from "@/components/toast-provider";
import { DashboardLoading, WorkspaceErrorState } from "@/features/dashboard/components/dashboard-states";
import { ProjectDetails, ProjectNotFound } from "@/features/projects/components/project-details";
import { ProjectForm } from "@/features/workspace/components/project-form";
import { TaskForm } from "@/features/workspace/components/task-form";
import { useWorkspace } from "@/features/workspace/workspace-context";
import type { ProjectDraft, Task, TaskDraft, TaskStatus } from "@/features/workspace/workspace-types";
import { apiErrorMessage } from "@/lib/api-client";

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const { data, loadState, loadError, retry, updateProject, deleteProject, createTask, updateTask, deleteTask, pendingMutation } = useWorkspace();
  const { notify } = useToast();
  const router = useRouter();
  const [modal, setModal] = useState<"project" | "create-task" | "edit-task" | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const project = data.projects.find((item) => item.id === id);
  const tasks = data.tasks.filter((item) => item.projectId === id);

  if (loadState === "loading") return <DashboardLoading />;
  if (loadState === "error") return <WorkspaceErrorState message={loadError} onRetry={retry} />;
  if (!project) return <div className="mx-auto max-w-7xl space-y-6"><Link href="/projects" className="inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">â† Back to projects</Link><ProjectNotFound /></div>;
  const currentProject = project;

  function closeModal() { setModal(null); setSelectedTask(null); }

  async function handleProjectSave(draft: ProjectDraft) {
    try { await updateProject(currentProject.id, draft); closeModal(); notify(`${draft.name} was updated.`); }
    catch (error) { notify(apiErrorMessage(error), "error"); }
  }

  async function handleTaskSave(draft: TaskDraft) {
    try {
      if (modal === "edit-task" && selectedTask) { await updateTask(selectedTask.id, draft); notify(`${draft.title} was updated.`); }
      else { const task = await createTask(currentProject.id, draft); notify(`${task.title} was added.`); }
      closeModal();
    } catch (error) { notify(apiErrorMessage(error), "error"); }
  }

  async function handleDeleteProject() {
    if (!window.confirm(`Delete â€œ${currentProject.name}â€? All associated tasks will also be permanently deleted from the database.`)) return;
    try { await deleteProject(currentProject.id); notify(`${currentProject.name} and its tasks were deleted.`); router.push("/projects"); }
    catch (error) { notify(apiErrorMessage(error), "error"); }
  }

  async function handleDeleteTask(task: Task) {
    if (!window.confirm(`Delete â€œ${task.title}â€? This cannot be undone.`)) return;
    try { await deleteTask(task.id); notify(`${task.title} was deleted.`); }
    catch (error) { notify(apiErrorMessage(error), "error"); }
  }

  async function handleStatusChange(task: Task, status: TaskStatus) {
    try {
      await updateTask(task.id, { title: task.title, description: task.description, priority: task.priority, status, dueDate: task.dueDate });
      notify(`${task.title} is now ${status.toLowerCase()}.`);
    } catch (error) { notify(apiErrorMessage(error), "error"); }
  }

  return <div className="space-y-6"><Link href="/projects" className="inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">â† Back to projects</Link><ProjectDetails project={project} tasks={tasks} isPending={Boolean(pendingMutation)} onEditProject={() => setModal("project")} onDeleteProject={handleDeleteProject} onAddTask={() => setModal("create-task")} onEditTask={(task) => { setSelectedTask(task); setModal("edit-task"); }} onDeleteTask={handleDeleteTask} onStatusChange={handleStatusChange} />{modal && <Modal title={modal === "project" ? "Edit project" : modal === "edit-task" ? "Edit task" : "Add a task"} description={modal === "project" ? "Keep the project details current." : "Capture the next piece of work for this project."} onClose={() => { if (!pendingMutation) closeModal(); }}>{modal === "project" ? <ProjectForm isSubmitting={pendingMutation === "update-project"} initialValues={{ name: project.name, description: project.description, status: project.status }} submitLabel="Save changes" onSubmit={handleProjectSave} onCancel={closeModal} /> : <TaskForm isSubmitting={pendingMutation === "create-task" || pendingMutation === "update-task"} initialValues={selectedTask ? { title: selectedTask.title, description: selectedTask.description, priority: selectedTask.priority, status: selectedTask.status, dueDate: selectedTask.dueDate } : undefined} submitLabel={modal === "edit-task" ? "Save changes" : "Add task"} onSubmit={handleTaskSave} onCancel={closeModal} />}</Modal>}</div>;
}
