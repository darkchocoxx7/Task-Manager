from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Generator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool


os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("ALLOW_DEVELOPMENT_REGISTRATION", "true")
os.environ.setdefault("SESSION_COOKIE_SECURE", "false")
os.environ.setdefault("CSRF_SECRET", "phase5-isolated-test-secret-material-0123456789")
os.environ.setdefault(
    "TRUSTED_FRONTEND_ORIGINS",
    '["http://localhost:3000", "http://127.0.0.1:3000"]',
)

from app.core.config import get_settings
from app.db.session import get_db_session
from app.models import User
from app.main import app
from app.services import auth as auth_service


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_DATABASE = "task_manager_test"
EXPECTED_MIGRATION_ROLE = "task_manager_test_migration"
EXPECTED_RUNTIME_ROLE = "task_manager_test_runtime"
EXPECTED_REVISION = "a0b3c4d5e6f7"
TEST_ORIGIN = "http://localhost:3000"
TEST_PASSWORD = "a synthetic phase five password"


class TestEnvironment(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env.test",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    test_database_name: str
    test_database_migration_user: str
    test_database_migration_password: str
    test_database_runtime_user: str
    test_database_runtime_password: str
    test_database_migration_url: str
    test_database_runtime_url: str


@dataclass(frozen=True)
class DatabaseIdentity:
    database: str
    user: str


@lru_cache(maxsize=1)
def load_test_environment() -> TestEnvironment:
    try:
        settings = TestEnvironment()
    except Exception as exc:  # pragma: no cover - pytest configuration failure
        raise pytest.UsageError(
            "Missing or invalid .env.test. Run scripts/provision_test_database.py first."
        ) from exc

    if settings.test_database_name != EXPECTED_DATABASE:
        raise pytest.UsageError("Tests refuse a database other than task_manager_test.")
    if settings.test_database_migration_user != EXPECTED_MIGRATION_ROLE:
        raise pytest.UsageError("Tests refuse an unexpected migration role.")
    if settings.test_database_runtime_user != EXPECTED_RUNTIME_ROLE:
        raise pytest.UsageError("Tests refuse an unexpected runtime role.")
    if not settings.test_database_migration_password or not settings.test_database_runtime_password:
        raise pytest.UsageError("Test database passwords must be configured.")

    _validate_url(
        settings.test_database_migration_url,
        database=settings.test_database_name,
        username=settings.test_database_migration_user,
    )
    _validate_url(
        settings.test_database_runtime_url,
        database=settings.test_database_name,
        username=settings.test_database_runtime_user,
    )
    if settings.test_database_migration_url == settings.test_database_runtime_url:
        raise pytest.UsageError("Test migration and runtime URLs must be different.")
    return settings


def _validate_url(url_text: str, *, database: str, username: str) -> None:
    try:
        url = make_url(url_text)
    except Exception as exc:
        raise pytest.UsageError("Test database URL is invalid.") from exc
    if url.drivername != "postgresql+psycopg":
        raise pytest.UsageError("Test database URLs must use PostgreSQL through Psycopg 3.")
    if url.host not in {"127.0.0.1", "localhost"}:
        raise pytest.UsageError("Test database URLs must target local PostgreSQL.")
    if url.database != database or url.username != username or not url.password:
        raise pytest.UsageError("Test database URL identity does not match its explicit role.")


def _identity(engine: Engine) -> DatabaseIdentity:
    with engine.connect() as connection:
        database, user = connection.execute(
            text("SELECT current_database(), current_user")
        ).one()
    return DatabaseIdentity(database=database, user=user)


def _engine(url: str) -> Engine:
    return create_engine(
        url,
        poolclass=NullPool,
        pool_pre_ping=True,
    )


def _run_alembic_with_test_url(settings: TestEnvironment) -> None:
    environment = os.environ.copy()
    environment["DATABASE_MIGRATION_URL"] = settings.test_database_migration_url
    environment["DATABASE_RUNTIME_URL"] = settings.test_database_runtime_url
    migration_engine = _engine(settings.test_database_migration_url)
    try:
        with migration_engine.connect() as connection:
            has_version_table = connection.execute(
                text("SELECT to_regclass('app.alembic_version') IS NOT NULL")
            ).scalar_one()
            expected_revision = (
                connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one()
                if has_version_table
                else "base"
            )
    finally:
        migration_engine.dispose()
    environment["MIGRATION_EXPECTED_DATABASE"] = EXPECTED_DATABASE
    environment["MIGRATION_EXPECTED_ROLE"] = EXPECTED_MIGRATION_ROLE
    environment["MIGRATION_EXPECTED_REVISION"] = expected_revision
    environment["MIGRATION_TARGET_MODE"] = "isolated_test"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Alembic could not upgrade the isolated test database.")


def _cleanup(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM app.tasks"))
        connection.execute(text("DELETE FROM app.projects"))
        connection.execute(text("DELETE FROM app.sessions"))
        connection.execute(text("DELETE FROM app.users"))


@pytest.fixture(scope="session")
def test_environment() -> TestEnvironment:
    settings = load_test_environment()
    migration_engine = _engine(settings.test_database_migration_url)
    runtime_engine = _engine(settings.test_database_runtime_url)
    try:
        migration_identity = _identity(migration_engine)
        runtime_identity = _identity(runtime_engine)
        if migration_identity != DatabaseIdentity(EXPECTED_DATABASE, EXPECTED_MIGRATION_ROLE):
            raise pytest.UsageError("Migration connection identity is not the expected test identity.")
        if runtime_identity != DatabaseIdentity(EXPECTED_DATABASE, EXPECTED_RUNTIME_ROLE):
            raise pytest.UsageError("Runtime connection identity is not the expected test identity.")

        development = get_settings()
        development_url = make_url(development.database_runtime_url)
        if development_url.database == EXPECTED_DATABASE:
            raise pytest.UsageError("Development and test database names must differ.")

        _run_alembic_with_test_url(settings)
        with migration_engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM app.alembic_version")
            ).scalar_one()
            if revision != EXPECTED_REVISION:
                raise pytest.UsageError("The test database is not at the expected Alembic head.")
        _cleanup(runtime_engine)
        yield settings
        _cleanup(runtime_engine)
    except (SQLAlchemyError, OSError) as exc:
        raise pytest.UsageError("The isolated test database is unavailable or unsafe.") from exc
    finally:
        migration_engine.dispose()
        runtime_engine.dispose()


@pytest.fixture(scope="session")
def test_engine(test_environment: TestEnvironment) -> Generator[Engine, None, None]:
    engine = _engine(test_environment.test_database_runtime_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def test_migration_engine(test_environment: TestEnvironment) -> Generator[Engine, None, None]:
    engine = _engine(test_environment.test_database_migration_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def isolate_test_rows(test_engine: Engine) -> Generator[None, None, None]:
    _cleanup(test_engine)
    auth_service.get_auth_rate_limiter.cache_clear()
    yield
    _cleanup(test_engine)


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            email = f"fixture-{uuid4()}@example.com"
            registration = test_client.post(
                "/api/v1/auth/register",
                headers={"Origin": TEST_ORIGIN},
                json={"email": email, "password": TEST_PASSWORD},
            )
            assert registration.status_code == 200, registration.text
            login = test_client.post(
                "/api/v1/auth/login",
                headers={"Origin": TEST_ORIGIN},
                json={"email": email, "password": TEST_PASSWORD},
            )
            assert login.status_code == 200, login.text
            csrf = test_client.get("/api/v1/auth/csrf")
            assert csrf.status_code == 200, csrf.text
            test_client.headers.update(
                {
                    "Origin": TEST_ORIGIN,
                    "X-CSRF-Token": csrf.json()["csrf_token"],
                }
            )
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db_session, None)


@pytest.fixture
def test_user_id(session_factory: sessionmaker[Session]):
    user_id = uuid4()
    with session_factory() as session:
        session.add(
            User(
                id=user_id,
                email=f"direct-{user_id}@example.com",
                email_normalized=f"direct-{user_id}@example.com",
                password_hash="synthetic-test-hash",
            )
        )
        session.commit()
    return user_id


class ProjectPayload(BaseModel):
    name: str = "Test project"
    description: str = "A valid test project description."
    status: str = "planning"


class TaskPayload(BaseModel):
    title: str = "Test task"
    description: str = "A valid test task."
    status: str = "todo"
    priority: str = "medium"
    due_date: str = "2024-02-29"


@pytest.fixture
def project_payload() -> dict[str, str]:
    return ProjectPayload().model_dump()


@pytest.fixture
def task_payload() -> dict[str, str]:
    return TaskPayload().model_dump()


@pytest.fixture
def create_project(client: TestClient, project_payload: dict[str, str]):
    def factory(**overrides: str) -> dict:
        payload = {**project_payload, **overrides}
        response = client.post("/api/v1/projects", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return factory


@pytest.fixture
def create_task(client: TestClient, task_payload: dict[str, str]):
    def factory(project_id: str, **overrides: str) -> dict:
        payload = {**task_payload, **overrides}
        response = client.post(f"/api/v1/projects/{project_id}/tasks", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return factory
