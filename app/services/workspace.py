from __future__ import annotations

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


def _project_rows(session: Session) -> list[tuple[object, ...]]:
    return list(
        session.execute(
            select(
                Project.id,
                Project.name,
                Project.description,
                Project.status,
                Project.sort_order,
            ).order_by(Project.sort_order, Project.id)
        ).tuples().all()
    )


def _task_rows(session: Session) -> list[tuple[object, ...]]:
    return list(
        session.execute(
            select(
                Task.id,
                Task.project_id,
                Task.title,
                Task.description,
                Task.status,
                Task.priority,
                Task.due_date,
                Task.sort_order,
            ).order_by(Task.sort_order, Task.id)
        ).tuples().all()
    )


def _expected_project_rows(payload: WorkspaceImportRequest) -> list[tuple[object, ...]]:
    return [
        (
            project.id,
            project.name,
            project.description,
            PROJECT_STATUS_MAP[project.status.value],
            index,
        )
        for index, project in enumerate(payload.projects)
    ]


def _expected_task_rows(payload: WorkspaceImportRequest) -> list[tuple[object, ...]]:
    return [
        (
            task.id,
            task.projectId,
            task.title,
            task.description,
            TASK_STATUS_MAP[task.status.value],
            TASK_PRIORITY_MAP[task.priority.value],
            task.dueDate,
            index,
        )
        for index, task in enumerate(payload.tasks)
    ]


def _matches_existing_workspace(session: Session, payload: WorkspaceImportRequest) -> bool:
    return _project_rows(session) == _expected_project_rows(payload) and _task_rows(session) == _expected_task_rows(payload)


def _insert_workspace(session: Session, payload: WorkspaceImportRequest) -> None:
    projects = [
        Project(
            id=project.id,
            name=project.name,
            description=project.description,
            status=PROJECT_STATUS_MAP[project.status.value],
            sort_order=index,
        )
        for index, project in enumerate(payload.projects)
    ]
    tasks = [
        Task(
            id=task.id,
            project_id=task.projectId,
            title=task.title,
            description=task.description,
            status=TASK_STATUS_MAP[task.status.value],
            priority=TASK_PRIORITY_MAP[task.priority.value],
            due_date=task.dueDate,
            sort_order=index,
        )
        for index, task in enumerate(payload.tasks)
    ]
    session.add_all(projects)
    session.flush()
    session.add_all(tasks)
    session.flush()


def import_workspace(session: Session, payload: WorkspaceImportRequest) -> WorkspaceImportResponse:
    """Atomically import one validated V2 workspace or recognize an identical retry."""

    _validate_relationships(payload)

    with session.begin():
        acquire_workspace_order_locks(session)
        project_count = session.scalar(select(func.count(Project.id))) or 0
        task_count = session.scalar(select(func.count(Task.id))) or 0

        if project_count or task_count:
            if _matches_existing_workspace(session, payload):
                return WorkspaceImportResponse(
                    result="already_imported",
                    project_count=len(payload.projects),
                    task_count=len(payload.tasks),
                )
            raise ApiError(
                409,
                "WORKSPACE_IMPORT_CONFLICT",
                "The database already contains a different workspace.",
            )

        _insert_workspace(session, payload)
        return WorkspaceImportResponse(
            result="imported",
            project_count=len(payload.projects),
            task_count=len(payload.tasks),
        )
