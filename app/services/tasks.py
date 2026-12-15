from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ResourceNotFoundError
from app.models import Project, Task
from app.schemas.common import CollectionResponse
from app.schemas.tasks import TaskCreate, TaskResponse, TaskUpdate
from app.services.ordering import TASK_ORDER_LOCK_KEY, acquire_order_lock, allocate_next_sort_order


def _task_statement(
    task_id: str | None = None,
    project_id: str | None = None,
    owner_id: UUID | None = None,
):
    statement = select(Task, Project.name).join(Project, Project.id == Task.project_id)
    if task_id is not None:
        statement = statement.where(Task.id == task_id)
    if project_id is not None:
        statement = statement.where(Task.project_id == project_id)
    if owner_id is not None:
        statement = statement.where(Project.owner_id == owner_id)
    return statement


def _task_response(task: Task, project_name: str) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        project_id=task.project_id,
        project_name=project_name,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        due_date=task.due_date,
        sort_order=task.sort_order,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def list_project_tasks(
    session: Session,
    project_id: str,
    owner_id: UUID,
    limit: int,
    offset: int,
) -> CollectionResponse[TaskResponse]:
    project_exists = session.scalar(
        select(Project.id).where(Project.id == project_id, Project.owner_id == owner_id)
    )
    if project_exists is None:
        raise ResourceNotFoundError("project")

    total = session.scalar(
        select(func.count(Task.id))
        .join(Project, Project.id == Task.project_id)
        .where(Task.project_id == project_id, Project.owner_id == owner_id)
    ) or 0
    rows = session.execute(
        _task_statement(project_id=project_id, owner_id=owner_id)
        .order_by(Task.sort_order, Task.id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [_task_response(task, project_name) for task, project_name in rows]
    return CollectionResponse[TaskResponse](items=items, total=int(total), limit=limit, offset=offset)


def get_task(session: Session, task_id: str, owner_id: UUID) -> TaskResponse:
    row = session.execute(_task_statement(task_id=task_id, owner_id=owner_id)).one_or_none()
    if row is None:
        raise ResourceNotFoundError("task")
    task, project_name = row
    return _task_response(task, project_name)


def create_task(session: Session, project_id: str, payload: TaskCreate, owner_id: UUID) -> TaskResponse:
    with session.begin():
        project_exists = session.scalar(
            select(Project.id).where(Project.id == project_id, Project.owner_id == owner_id)
        )
        if project_exists is None:
            raise ResourceNotFoundError("project")

        task = Task(
            project_id=project_id,
            title=payload.title,
            description=payload.description,
            status=payload.status.value,
            priority=payload.priority.value,
            due_date=payload.due_date,
            sort_order=allocate_next_sort_order(session, Task, TASK_ORDER_LOCK_KEY),
        )
        session.add(task)
        session.flush()
        session.refresh(task)
        row = session.execute(_task_statement(task_id=task.id, owner_id=owner_id)).one()
        return _task_response(row[0], row[1])


def update_task(
    session: Session,
    task_id: str,
    payload: TaskUpdate,
    owner_id: UUID,
) -> TaskResponse:
    if not payload.model_fields_set:
        raise ApiError(422, "EMPTY_UPDATE", "At least one task field is required.")

    with session.begin():
        acquire_order_lock(session, TASK_ORDER_LOCK_KEY)
        task = session.scalar(
            select(Task)
            .join(Project, Project.id == Task.project_id)
            .where(Task.id == task_id, Project.owner_id == owner_id)
            .with_for_update()
        )
        if task is None:
            raise ResourceNotFoundError("task")

        if "title" in payload.model_fields_set:
            task.title = payload.title  # type: ignore[assignment]
        if "description" in payload.model_fields_set:
            task.description = payload.description  # type: ignore[assignment]
        if "status" in payload.model_fields_set:
            task.status = payload.status.value  # type: ignore[union-attr]
        if "priority" in payload.model_fields_set:
            task.priority = payload.priority.value  # type: ignore[union-attr]
        if "due_date" in payload.model_fields_set:
            task.due_date = payload.due_date  # type: ignore[assignment]

        session.flush()
        session.refresh(task)
        row = session.execute(_task_statement(task_id=task.id, owner_id=owner_id)).one()
        return _task_response(row[0], row[1])


def delete_task(session: Session, task_id: str, owner_id: UUID) -> None:
    with session.begin():
        acquire_order_lock(session, TASK_ORDER_LOCK_KEY)
        task = session.scalar(
            select(Task)
            .join(Project, Project.id == Task.project_id)
            .where(Task.id == task_id, Project.owner_id == owner_id)
            .with_for_update()
        )
        if task is None:
            raise ResourceNotFoundError("task")
        session.delete(task)
