from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import DatabaseUnavailableError, get_db_session


router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    """Return the unchanged liveness response."""

    return {"status": "ok"}


@router.get("/health/database")
def database_readiness(
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, str]:
    """Check database connectivity without exposing connection details."""

    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise DatabaseUnavailableError("Database is unavailable.") from exc

    return {"status": "ok", "database": "ok"}
