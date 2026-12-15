from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import Project, Task
from app.schemas.workspace import WorkspaceImportRequest, WorkspaceImportResponse
from app.services.ordering import acquire_workspace_order_locks


PROJECT_STATUS_MAP = {
    "On track": "on_track",
    "At risk": "at_risk",
    "Planning": "planning",
}
TASK_STATUS_MAP = {
    "Todo": "todo",
    "In progress": "in_progress",
    "Completed": "completed",
}
TASK_PRIORITY_MAP = {
    "Low": "low",
    "Medium": "medium",
    "High": "high",
}


def _import_validation_error(fields: list[dict[str, str]]) -> None:
    raise ApiError(
        422,
        "IMPORT_VALIDATION_ERROR",
        "The workspace import payload is invalid.",
        fields=fields,
    )


def _validate_relationships(payload: WorkspaceImportRequest) -> None:
    fields: list[dict[str, str]] = []
    identifiers: dict[str, str] = {}
    project_ids = {project.id for project in payload.projects}

    for index, project in enumerate(payload.projects):
        if project.id in identifiers:
            fields.append(
                {
                    "field": f"projects.{index}.id",
                    "code": "duplicate_id",
                    "message": "Project identifier is duplicated in the workspace.",
                }
            )
        else:
            identifiers[project.id] = "project"

    for index, task in enumerate(payload.tasks):
        if task.id in identifiers:
            fields.append(
                {
                    "field": f"tasks.{index}.id",
                    "code": "duplicate_id",
                    "message": "Task identifier collides with another workspace record.",
                }
            )
        else:
            identifiers[task.id] = "task"
        if task.projectId not in project_ids:
            fields.append(
                {
                    "field": f"tasks.{index}.projectId",
                    "code": "orphan_task",
                    "message": "Task must reference a project in the imported workspace.",
                }
            )

    if fields:
        _import_validation_error(fields)


def _insert_workspace(session: Session, payload: WorkspaceImportRequest, owner_id: UUID) -> None:
    project_id_map = {project.id: str(uuid4()) for project in payload.projects}
    project_sort_start = (session.scalar(select(func.max(Project.sort_order))) or -1) + 1
    task_sort_start = (session.scalar(select(func.max(Task.sort_order))) or -1) + 1
    projects = [
        Project(
            id=project_id_map[project.id],
            owner_id=owner_id,
            name=project.name,
            description=project.description,
            status=PROJECT_STATUS_MAP[project.status.value],
            sort_order=project_sort_start + index,
        )
        for index, project in enumerate(payload.projects)
    ]
    tasks = [
        Task(
            id=str(uuid4()),
            project_id=project_id_map[task.projectId],
            title=task.title,
            description=task.description,
            status=TASK_STATUS_MAP[task.status.value],
            priority=TASK_PRIORITY_MAP[task.priority.value],
            due_date=task.dueDate,
            sort_order=task_sort_start + index,
        )
        for index, task in enumerate(payload.tasks)
    ]
    session.add_all(projects)
    session.flush()
    session.add_all(tasks)
    session.flush()


def import_workspace(
    session: Session,
    payload: WorkspaceImportRequest,
    owner_id: UUID,
) -> WorkspaceImportResponse:
    """Atomically import a legacy workspace into one authenticated account."""

    _validate_relationships(payload)

    with session.begin():
        acquire_workspace_order_locks(session)
        project_count = session.scalar(
            select(func.count(Project.id)).where(Project.owner_id == owner_id)
        ) or 0

        if project_count:
            raise ApiError(
                409,
                "WORKSPACE_IMPORT_CONFLICT",
                "The account workspace is not empty.",
            )

        _insert_workspace(session, payload, owner_id)
        return WorkspaceImportResponse(
            result="imported",
            project_count=len(payload.projects),
            task_count=len(payload.tasks),
        )
