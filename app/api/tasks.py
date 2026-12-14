from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.common import CollectionResponse
from app.schemas.tasks import TaskCreate, TaskResponse, TaskUpdate
from app.services import tasks


router = APIRouter(prefix="/api/v1", tags=["tasks"])
SessionDependency = Annotated[Session, Depends(get_db_session)]
ResourceId = Annotated[str, Path(min_length=1, max_length=255)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/projects/{project_id}/tasks", response_model=CollectionResponse[TaskResponse])
def list_project_tasks(
    project_id: ResourceId,
    session: SessionDependency,
    limit: Limit = 50,
    offset: Offset = 0,
) -> CollectionResponse[TaskResponse]:
    return tasks.list_project_tasks(session, project_id, limit, offset)


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    project_id: ResourceId,
    payload: TaskCreate,
    session: SessionDependency,
) -> TaskResponse:
    return tasks.create_task(session, project_id, payload)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: ResourceId, session: SessionDependency) -> TaskResponse:
    return tasks.get_task(session, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: ResourceId,
    payload: TaskUpdate,
    session: SessionDependency,
) -> TaskResponse:
    return tasks.update_task(session, task_id, payload)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: ResourceId, session: SessionDependency) -> Response:
    tasks.delete_task(session, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
