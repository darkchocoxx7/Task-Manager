from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.common import CollectionResponse
from app.schemas.projects import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services import projects


router = APIRouter(prefix="/api/v1/projects", tags=["projects"])
SessionDependency = Annotated[Session, Depends(get_db_session)]
ProjectId = Annotated[str, Path(min_length=1, max_length=255)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("", response_model=CollectionResponse[ProjectResponse])
def list_projects(
    session: SessionDependency,
    limit: Limit = 50,
    offset: Offset = 0,
) -> CollectionResponse[ProjectResponse]:
    return projects.list_projects(session, limit, offset)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: SessionDependency) -> ProjectResponse:
    return projects.create_project(session, payload)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: ProjectId, session: SessionDependency) -> ProjectResponse:
    return projects.get_project(session, project_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: ProjectId,
    payload: ProjectUpdate,
    session: SessionDependency,
) -> ProjectResponse:
    return projects.update_project(session, project_id, payload)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: ProjectId, session: SessionDependency) -> Response:
    projects.delete_project(session, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
