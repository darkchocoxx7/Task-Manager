from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedSession, CsrfProtectedSessionDependency, current_session
from app.db.session import get_db_session
from app.schemas.common import CollectionResponse
from app.schemas.projects import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services import projects


router = APIRouter(prefix="/api/v1/projects", tags=["projects"])
SessionDependency = Annotated[Session, Depends(get_db_session)]
AuthenticatedDependency = Annotated[AuthenticatedSession, Depends(current_session)]
ProjectId = Annotated[str, Path(min_length=1, max_length=255)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("", response_model=CollectionResponse[ProjectResponse])
def list_projects(
    session: SessionDependency,
    authenticated: AuthenticatedDependency,
    response: Response,
    limit: Limit = 50,
    offset: Offset = 0,
) -> CollectionResponse[ProjectResponse]:
    response.headers["Cache-Control"] = "no-store"
    return projects.list_projects(session, authenticated.user_id, limit, offset)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    session: SessionDependency,
    authenticated: CsrfProtectedSessionDependency,
    response: Response,
) -> ProjectResponse:
    response.headers["Cache-Control"] = "no-store"
    return projects.create_project(session, payload, authenticated.user_id)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: ProjectId,
    session: SessionDependency,
    authenticated: AuthenticatedDependency,
    response: Response,
) -> ProjectResponse:
    response.headers["Cache-Control"] = "no-store"
    return projects.get_project(session, project_id, authenticated.user_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: ProjectId,
    payload: ProjectUpdate,
    session: SessionDependency,
    authenticated: CsrfProtectedSessionDependency,
    response: Response,
) -> ProjectResponse:
    response.headers["Cache-Control"] = "no-store"
    return projects.update_project(session, project_id, payload, authenticated.user_id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: ProjectId,
    session: SessionDependency,
    authenticated: CsrfProtectedSessionDependency,
) -> Response:
    projects.delete_project(session, project_id, authenticated.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"Cache-Control": "no-store"})
