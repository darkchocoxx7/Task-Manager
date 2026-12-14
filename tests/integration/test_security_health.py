from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.session import DatabaseUnavailableError, get_db_session
from app.main import app


pytestmark = pytest.mark.integration


def test_health_endpoints_preserve_contract(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

    response = client.get("/health/database")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_liveness_remains_available_when_database_readiness_fails(client: TestClient) -> None:
    def unavailable_session():
        raise DatabaseUnavailableError("injected database outage")
        yield  # pragma: no cover

    original = app.dependency_overrides.get(get_db_session)
    app.dependency_overrides[get_db_session] = unavailable_session
    try:
        assert client.get("/health").json() == {"status": "ok"}
        response = client.get("/health/database")
    finally:
        if original is None:
            app.dependency_overrides.pop(get_db_session, None)
        else:
            app.dependency_overrides[get_db_session] = original
    assert response.status_code == 503
    assert response.json() == {
        "detail": {
            "code": "DATABASE_UNAVAILABLE",
            "message": "Database is unavailable.",
        }
    }


def test_cors_allows_only_documented_local_origins(client: TestClient) -> None:
    for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
        response = client.options(
            "/api/v1/projects",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        assert "POST" in response.headers["access-control-allow-methods"]

    response = client.options(
        "/api/v1/projects",
        headers={
            "Origin": "https://not-local.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_runtime_role_cannot_modify_schema_or_migration_history(test_migration_engine, test_engine) -> None:
    with test_engine.connect() as connection:
        for statement in (
            "CREATE TABLE app.runtime_forbidden_table (id integer)",
            "ALTER TABLE app.projects ADD COLUMN runtime_forbidden integer",
            "DROP TABLE app.projects",
            "SELECT * FROM app.alembic_version",
        ):
            with pytest.raises(SQLAlchemyError):
                connection.execute(text(statement))
            connection.rollback()

    with test_migration_engine.connect() as connection:
        owner = connection.execute(
            text(
                "SELECT tableowner FROM pg_tables "
                "WHERE schemaname = 'app' AND tablename = 'projects'"
            )
        ).scalar_one()
    assert owner == "task_manager_test_migration"


def test_test_runtime_role_cannot_connect_to_development_database(test_environment) -> None:
    development = get_settings()
    development_url = make_url(development.database_runtime_url)
    test_url = make_url(test_environment.test_database_runtime_url)
    assert development_url.database != test_environment.test_database_name
    forbidden_url = development_url.set(
        username=test_url.username,
        password=test_url.password,
    )
    engine = create_engine(forbidden_url, poolclass=NullPool, connect_args={"connect_timeout": 3})
    try:
        with pytest.raises(SQLAlchemyError):
            with engine.connect():
                raise AssertionError("test runtime unexpectedly connected to development database")
    finally:
        engine.dispose()


def test_error_responses_do_not_expose_database_details(client: TestClient, project_payload) -> None:
    response = client.post("/api/v1/projects", json={**project_payload, "status": "not-valid"})
    body = response.text.lower()
    assert response.status_code == 422
    assert "password" not in body
    assert "postgresql" not in body
    assert "select " not in body
    assert "stack trace" not in body
