from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings


class DatabaseUnavailableError(RuntimeError):
    """Raised when database configuration or connectivity is unavailable."""


def _create_engine(url: str, settings: Settings) -> Engine:
    if not url:
        raise DatabaseUnavailableError("Database configuration is unavailable.")

    try:
        return create_engine(
            url,
            pool_pre_ping=True,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_timeout=settings.database_pool_timeout_seconds,
            pool_recycle=settings.database_pool_recycle_seconds,
        )
    except SQLAlchemyError as exc:
        raise DatabaseUnavailableError("Database configuration is unavailable.") from exc


@lru_cache(maxsize=1)
def get_runtime_engine() -> Engine:
    settings = get_settings()
    return _create_engine(settings.database_runtime_url, settings)


@lru_cache(maxsize=1)
def get_migration_engine() -> Engine:
    settings = get_settings()
    return _create_engine(settings.database_migration_url, settings)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_runtime_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session() -> Generator[Session, None, None]:
    """Yield one runtime session and always close it without committing."""

    try:
        session = get_session_factory()()
    except (DatabaseUnavailableError, SQLAlchemyError) as exc:
        raise DatabaseUnavailableError("Database is unavailable.") from exc

    try:
        yield session
    finally:
        session.close()
