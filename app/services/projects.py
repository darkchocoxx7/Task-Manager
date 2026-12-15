from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ResourceNotFoundError
from app.models import Project, Task
from app.models.values import TaskStatus
from app.schemas.common import CollectionResponse
from app.schemas.projects import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services.ordering import PROJECT_ORDER_LOCK_KEY, acquire_order_lock, allocate_next_sort_order


def calculate_progress(completed_tasks: int, total_tasks: int) -> int:
    """Match positive-number JavaScript Math.round semantics exactly."""

    if total_tasks == 0:
        return 0
    return (completed_tasks * 100 * 2 + total_tasks) // (2 * total_tasks)


def _project_summary_statement(project_id: str | None = None, owner_id: UUID | None = None):
    completed_count = func.count(Task.id).filter(Task.status == TaskStatus.COMPLETED.value)
    statement = (
        select(
            Project,
            func.count(Task.id).label("total_tasks"),
            completed_count.label("completed_tasks"),
        )
        .outerjoin(Task, Task.project_id == Project.id)
        .group_by(Project.id)
    )
    if project_id is not None:
        statement = statement.where(Project.id == project_id)
    if owner_id is not None:
        statement = statement.where(Project.owner_id == owner_id)
    return statement


def _project_response(project: Project, total_tasks: int, completed_tasks: int) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        status=project.status,
        progress=calculate_progress(completed_tasks, total_tasks),
        sort_order=project.sort_order,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def list_projects(
    session: Session,
    owner_id: UUID,
    limit: int,
    offset: int,
) -> CollectionResponse[ProjectResponse]:
    total = session.scalar(select(func.count(Project.id)).where(Project.owner_id == owner_id)) or 0
    rows = session.execute(
        _project_summary_statement(owner_id=owner_id)
        .order_by(Project.sort_order, Project.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [_project_response(project, total_tasks, completed_tasks) for project, total_tasks, completed_tasks in rows]
    return CollectionResponse[ProjectResponse](items=items, total=int(total), limit=limit, offset=offset)


def get_project(session: Session, project_id: str, owner_id: UUID) -> ProjectResponse:
    row = session.execute(_project_summary_statement(project_id, owner_id)).one_or_none()
    if row is None:
        raise ResourceNotFoundError("project")
    project, total_tasks, completed_tasks = row
    return _project_response(project, total_tasks, completed_tasks)


def create_project(session: Session, payload: ProjectCreate, owner_id: UUID) -> ProjectResponse:
    with session.begin():
        project = Project(
            owner_id=owner_id,
            name=payload.name,
            description=payload.description,
            status=payload.status.value,
            sort_order=allocate_next_sort_order(session, Project, PROJECT_ORDER_LOCK_KEY),
        )
        session.add(project)
        session.flush()
        session.refresh(project)
        row = session.execute(_project_summary_statement(project.id)).one()
        return _project_response(row[0], row[1], row[2])


def update_project(
    session: Session,
    project_id: str,
    payload: ProjectUpdate,
    owner_id: UUID,
) -> ProjectResponse:
    if not payload.model_fields_set:
        raise ApiError(422, "EMPTY_UPDATE", "At least one project field is required.")

    with session.begin():
        acquire_order_lock(session, PROJECT_ORDER_LOCK_KEY)
        project = session.scalar(
            select(Project)
            .where(Project.id == project_id, Project.owner_id == owner_id)
            .with_for_update()
        )
        if project is None:
            raise ResourceNotFoundError("project")

        if "name" in payload.model_fields_set:
            project.name = payload.name  # type: ignore[assignment]
        if "description" in payload.model_fields_set:
            project.description = payload.description  # type: ignore[assignment]
        if "status" in payload.model_fields_set:
            project.status = payload.status.value  # type: ignore[union-attr]

        session.flush()
        session.refresh(project)
        row = session.execute(_project_summary_statement(project.id, owner_id)).one()
        return _project_response(row[0], row[1], row[2])


def delete_project(session: Session, project_id: str, owner_id: UUID) -> None:
    with session.begin():
        acquire_order_lock(session, PROJECT_ORDER_LOCK_KEY)
        project = session.scalar(
            select(Project)
            .where(Project.id == project_id, Project.owner_id == owner_id)
            .with_for_update()
        )
        if project is None:
            raise ResourceNotFoundError("project")
        session.delete(project)
