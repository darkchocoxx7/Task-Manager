from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import CsrfProtectedSessionDependency
from app.db.session import get_db_session
from app.schemas.workspace import WorkspaceImportRequest, WorkspaceImportResponse
from app.services.workspace import import_workspace


router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])
SessionDependency = Annotated[Session, Depends(get_db_session)]


@router.post("/import", response_model=WorkspaceImportResponse)
def import_legacy_workspace(
    payload: WorkspaceImportRequest,
    response: Response,
    session: SessionDependency,
    authenticated: CsrfProtectedSessionDependency,
) -> WorkspaceImportResponse:
    result = import_workspace(session, payload, authenticated.user_id)
    response.headers["Cache-Control"] = "no-store"
    response.status_code = (
        status.HTTP_201_CREATED
        if result.result == "imported"
        else status.HTTP_200_OK
    )
    return result
