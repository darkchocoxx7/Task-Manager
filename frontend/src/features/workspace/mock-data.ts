import type { Project, Task, WorkspaceData } from "./workspace-types.ts";

const projectDefinitions: Omit<Project, "progress">[] = [
  { id: "website-refresh", name: "Website refresh", description: "A sharper, more helpful home for the product.", status: "On track" },
  { id: "mobile-app", name: "Mobile app", description: "Bring the core workflow to smaller screens.", status: "On track" },
  { id: "brand-system", name: "Brand system", description: "A shared visual language for the whole team.", status: "At risk" },
  { id: "team-onboarding", name: "Team onboarding", description: "Make the first week feel simple and welcoming.", status: "Planning" },
];

const tasks: Task[] = [
  { id: "task-1", title: "Review homepage copy", description: "Tighten the welcome message and make the next step clear.", projectId: "website-refresh", projectName: "Website refresh", priority: "High", status: "In progress", dueDate: "2026-12-11" },
  { id: "task-2", title: "Map the first-run experience", description: "Outline the first five minutes for a new mobile user.", projectId: "mobile-app", projectName: "Mobile app", priority: "Medium", status: "Todo", dueDate: "2026-12-12" },
  { id: "task-3", title: "Approve color foundations", description: "Confirm the palette and usage guidance for the product.", projectId: "brand-system", projectName: "Brand system", priority: "High", status: "In progress", dueDate: "2026-12-18" },
  { id: "task-4", title: "Share the launch checklist", description: "Send the onboarding checklist to the team.", projectId: "team-onboarding", projectName: "Team onboarding", priority: "Low", status: "Completed", dueDate: "2026-12-16" },
  { id: "task-5", title: "Prepare usability session", description: "Gather the flows and questions for the next research session.", projectId: "website-refresh", projectName: "Website refresh", priority: "Medium", status: "Completed", dueDate: "2026-12-20" },
  { id: "task-6", title: "Set up navigation states", description: "Document the selected, hover, and mobile navigation states.", projectId: "mobile-app", projectName: "Mobile app", priority: "Low", status: "Completed", dueDate: "2026-12-14" },
];

export function deriveWorkspaceData(data: Omit<WorkspaceData, "projects"> & { projects: Omit<Project, "progress">[] | Project[] }): WorkspaceData {
  const projects = data.projects.map((project) => {
    const projectTasks = data.tasks.filter((task) => task.projectId === project.id);
    const completed = projectTasks.filter((task) => task.status === "Completed").length;
    return { ...project, progress: projectTasks.length === 0 ? 0 : Math.round((completed / projectTasks.length) * 100) };
  });
  return { projects, tasks: data.tasks };
}

export const workspaceMockData: WorkspaceData = deriveWorkspaceData({ projects: projectDefinitions, tasks });
