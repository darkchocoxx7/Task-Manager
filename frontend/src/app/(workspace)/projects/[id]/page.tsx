"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { Modal } from "@/components/modal";
import { useToast } from "@/components/toast-provider";
import { DashboardLoading } from "@/features/dashboard/components/dashboard-states";
import { ProjectDetails, ProjectNotFound } from "@/features/projects/components/project-details";
import { ProjectForm } from "@/features/workspace/components/project-form";
import { TaskForm } from "@/features/workspace/components/task-form";
import { useWorkspace } from "@/features/workspace/workspace-context";
import { workspaceRepository } from "@/features/workspace/workspace-repository";
import type { ProjectDraft, Task, TaskDraft, TaskStatus } from "@/features/workspace/workspace-types";

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const { data, isHydrated, updateProject, deleteProject, createTask, updateTask, deleteTask } = useWorkspace();
  const { notify } = useToast();
  const router = useRouter();
  const [modal, setModal] = useState<"project" | "create-task" | "edit-task" | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const result = workspaceRepository.getProjectById(data, id);

  if (!isHydrated) return <DashboardLoading />;
  if (!result) return <div className="mx-auto max-w-7xl space-y-6"><Link href="/projects" className="inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">← Back to projects</Link><ProjectNotFound /></div>;

  const { project, tasks } = result;
  function closeModal() { setModal(null); setSelectedTask(null); }
  function handleProjectSave(draft: ProjectDraft) { updateProject(project.id, draft); closeModal(); notify(`${draft.name} was updated.`); }
  function handleTaskSave(draft: TaskDraft) {
    if (modal === "edit-task" && selectedTask) { updateTask(selectedTask.id, draft); notify(`${draft.title} was updated.`); }
    else { const task = createTask(project.id, draft); if (task) notify(`${task.title} was added.`); }
    closeModal();
  }
  function handleDeleteProject() {
    if (window.confirm(`Delete “${project.name}”? All associated tasks will also be permanently deleted from local demo storage.`)) {
      const deleted = deleteProject(project.id);
      if (deleted) { notify(`${deleted.name} and its tasks were deleted.`); router.push("/projects"); }
    }
  }
  function handleDeleteTask(task: Task) {
    if (window.confirm(`Delete “${task.title}”? This cannot be undone.`)) { deleteTask(task.id); notify(`${task.title} was deleted.`); }
  }
  function handleStatusChange(task: Task, status: TaskStatus) { updateTask(task.id, { title: task.title, description: task.description, priority: task.priority, status, dueDate: task.dueDate }); notify(`${task.title} is now ${status.toLowerCase()}.`); }

  return <div className="space-y-6"><Link href="/projects" className="inline-flex text-sm font-semibold text-brand-700 hover:text-brand-900">← Back to projects</Link><ProjectDetails project={project} tasks={tasks} onEditProject={() => setModal("project")} onDeleteProject={handleDeleteProject} onAddTask={() => setModal("create-task")} onEditTask={(task) => { setSelectedTask(task); setModal("edit-task"); }} onDeleteTask={handleDeleteTask} onStatusChange={handleStatusChange} />{modal && <Modal title={modal === "project" ? "Edit project" : modal === "edit-task" ? "Edit task" : "Add a task"} description={modal === "project" ? "Keep the project details current." : "Capture the next piece of work for this project."} onClose={closeModal}>{modal === "project" ? <ProjectForm initialValues={{ name: project.name, description: project.description, status: project.status }} submitLabel="Save changes" onSubmit={handleProjectSave} onCancel={closeModal} /> : <TaskForm initialValues={selectedTask ? { title: selectedTask.title, description: selectedTask.description, priority: selectedTask.priority, status: selectedTask.status, dueDate: selectedTask.dueDate } : undefined} submitLabel={modal === "edit-task" ? "Save changes" : "Add task"} onSubmit={handleTaskSave} onCancel={closeModal} />}</Modal>}</div>;
}
