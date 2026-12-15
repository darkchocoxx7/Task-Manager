from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.passwords import hash_password
from app.db.base import Base
from app.scripts.assign_legacy_owner import LegacyOwnerAssignmentError, assign_legacy_owner


pytestmark = [pytest.mark.integration]

ROOT = Path(__file__).resolve().parents[2]
REVISION_V3 = "5e5a51b25895"
REVISION_A = "9f2a6c7d8e10"
REVISION_B = "a0b3c4d5e6f7"


class Phase3TestSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env.test",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    test_database_name: str
    test_database_migration_user: str
    test_database_runtime_user: str
    test_database_migration_url: str
    test_database_runtime_url: str


def _run_alembic(settings: Phase3TestSettings, *arguments: str) -> subprocess.CompletedProcess[str]:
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
    environment["MIGRATION_EXPECTED_DATABASE"] = settings.test_database_name
    environment["MIGRATION_EXPECTED_ROLE"] = settings.test_database_migration_user
    environment["MIGRATION_EXPECTED_REVISION"] = expected_revision
    environment["MIGRATION_TARGET_MODE"] = "isolated_test"
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def _engine(url: str) -> Engine:
    return create_engine(url, poolclass=NullPool, pool_pre_ping=True)


def _cleanup(runtime_engine: Engine) -> None:
    with runtime_engine.begin() as connection:
        connection.execute(text("DELETE FROM app.tasks"))
        connection.execute(text("DELETE FROM app.projects"))
        connection.execute(text("DELETE FROM app.sessions"))
        connection.execute(text("DELETE FROM app.users"))


@pytest.fixture(scope="module")
def phase3_database() -> tuple[Phase3TestSettings, Engine, Engine]:
    settings = Phase3TestSettings()
    assert settings.test_database_name == "task_manager_test"
    assert settings.test_database_migration_user == "task_manager_test_migration"
    assert settings.test_database_runtime_user == "task_manager_test_runtime"
    migration_url = make_url(settings.test_database_migration_url)
    runtime_url = make_url(settings.test_database_runtime_url)
    assert migration_url.database == "task_manager_test"
    assert runtime_url.database == "task_manager_test"
    assert migration_url.username == "task_manager_test_migration"
    assert runtime_url.username == "task_manager_test_runtime"
    assert migration_url.host in {"127.0.0.1", "localhost"}
    assert runtime_url.host in {"127.0.0.1", "localhost"}
    assert make_url(get_settings().database_runtime_url).database != settings.test_database_name

    migration_engine = _engine(settings.test_database_migration_url)
    runtime_engine = _engine(settings.test_database_runtime_url)
    with migration_engine.connect() as connection:
        current_revision = connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one()
    if current_revision == REVISION_B:
        downgraded = _run_alembic(settings, "downgrade", REVISION_A)
        assert downgraded.returncode == 0, downgraded.stdout + downgraded.stderr
    else:
        assert current_revision == REVISION_A
    with migration_engine.connect() as connection:
        assert tuple(connection.execute(text("SELECT current_database(), current_user")).one()) == (
            "task_manager_test",
            "task_manager_test_migration",
        )
        assert connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one() == REVISION_A
    with runtime_engine.connect() as connection:
        assert tuple(connection.execute(text("SELECT current_database(), current_user")).one()) == (
            "task_manager_test",
            "task_manager_test_runtime",
        )

    _cleanup(runtime_engine)
    try:
        yield settings, migration_engine, runtime_engine
    finally:
        _cleanup(runtime_engine)
        restored = _run_alembic(settings, "upgrade", "head")
        assert restored.returncode == 0, restored.stdout + restored.stderr
        migration_engine.dispose()
        runtime_engine.dispose()


def test_v3_ownership_migration_preserves_data_and_enforces_final_schema(phase3_database) -> None:
    settings, migration_engine, runtime_engine = phase3_database
    created_at = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    updated_at = datetime(2024, 1, 3, 4, 5, 6, tzinfo=timezone.utc)
    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app.projects "
                "(id, name, description, status, sort_order, created_at, updated_at) "
                "VALUES (:id, :name, :description, :status, :sort_order, :created_at, :updated_at)"
            ),
            {
                "id": "phase3-legacy-project",
                "name": "Preserved project",
                "description": "A preserved V3 project description.",
                "status": "planning",
                "sort_order": 42,
                "created_at": created_at,
                "updated_at": updated_at,
            },
        )
        connection.execute(
            text(
                "INSERT INTO app.tasks "
                "(id, project_id, title, description, status, priority, due_date, sort_order, created_at, updated_at) "
                "VALUES (:id, :project_id, :title, :description, :status, :priority, :due_date, :sort_order, :created_at, :updated_at)"
            ),
            {
                "id": "phase3-legacy-task",
                "project_id": "phase3-legacy-project",
                "title": "Preserved task",
                "description": "A preserved V3 task.",
                "status": "todo",
                "priority": "medium",
                "due_date": "2024-02-29",
                "sort_order": 7,
                "created_at": created_at,
                "updated_at": updated_at,
            },
        )

    failed_upgrade = _run_alembic(settings, "upgrade", "head")
    assert failed_upgrade.returncode != 0
    assert "designated owner" in (failed_upgrade.stdout + failed_upgrade.stderr)
    with migration_engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one() == REVISION_A

    legacy_hash = hash_password("synthetic legacy owner password")
    failed_once = False

    def fail_after_user_flush(_session, _flush_context) -> None:
        nonlocal failed_once
        if not failed_once:
            failed_once = True
            raise RuntimeError("injected owner provisioning failure")

    event.listen(Session, "after_flush", fail_after_user_flush)
    try:
        with pytest.raises(RuntimeError, match="injected owner provisioning failure"):
            with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
                assign_legacy_owner(session, " Legacy.Owner@Example.com ", legacy_hash)
    finally:
        event.remove(Session, "after_flush", fail_after_user_flush)
    with runtime_engine.connect() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM app.users WHERE email_normalized = 'legacy.owner@example.com'")
        ).scalar_one() == 0
        assert connection.execute(
            text("SELECT count(*) FROM app.projects WHERE owner_id IS NOT NULL")
        ).scalar_one() == 0

    with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
        report = assign_legacy_owner(session, " Legacy.Owner@Example.com ", legacy_hash)
    assert report.created_user is True
    assert report.project_count == 1
    assert report.assigned_count == 1

    successful_upgrade = _run_alembic(settings, "upgrade", "head")
    assert successful_upgrade.returncode == 0, successful_upgrade.stdout + successful_upgrade.stderr
    with migration_engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one() == REVISION_B

    with runtime_engine.connect() as connection:
        project = connection.execute(
            text(
                "SELECT id, name, description, status, sort_order, created_at, updated_at, owner_id "
                "FROM app.projects WHERE id = 'phase3-legacy-project'"
            )
        ).one()
        task = connection.execute(
            text(
                "SELECT id, project_id, title, description, status, priority, due_date, sort_order, created_at, updated_at "
                "FROM app.tasks WHERE id = 'phase3-legacy-task'"
            )
        ).one()
        assert project.name == "Preserved project"
        assert project.description == "A preserved V3 project description."
        assert project.status == "planning"
        assert project.sort_order == 42
        assert project.created_at == created_at
        assert project.updated_at == updated_at
        assert project.owner_id is not None
        assert task.project_id == "phase3-legacy-project"
        assert task.sort_order == 7
        assert task.created_at == created_at
        assert task.updated_at == updated_at

    with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
        rerun = assign_legacy_owner(session, "legacy.owner@example.com")
    assert rerun.created_user is False
    assert rerun.already_assigned is True
    assert rerun.assigned_count == 0

    conflicting_user_id = uuid4()
    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app.users "
                "(id, email, email_normalized, password_hash) "
                "VALUES (:id, 'conflict@example.com', 'conflict@example.com', :password_hash)"
            ),
            {"id": conflicting_user_id, "password_hash": legacy_hash},
        )
        connection.execute(
            text(
                "INSERT INTO app.projects "
                "(id, name, description, status, sort_order, owner_id) "
                "VALUES ('phase3-conflict-project', 'Conflict', 'Conflict description.', 'planning', 99, :owner_id)"
            ),
            {"owner_id": conflicting_user_id},
        )
    with pytest.raises(LegacyOwnerAssignmentError):
        with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
            assign_legacy_owner(session, "legacy.owner@example.com")
    with runtime_engine.begin() as connection:
        assert connection.execute(
            text("SELECT owner_id FROM app.projects WHERE id = 'phase3-conflict-project'")
        ).scalar_one() == conflicting_user_id
        connection.execute(text("DELETE FROM app.projects WHERE id = 'phase3-conflict-project'"))
        connection.execute(text("DELETE FROM app.users WHERE id = :id"), {"id": conflicting_user_id})

    with runtime_engine.connect() as connection:
        owner_id = connection.execute(
            text("SELECT owner_id FROM app.projects WHERE id = 'phase3-legacy-project'")
        ).scalar_one()
        assert connection.execute(
            text("SELECT octet_length(token_hash) FROM app.sessions WHERE false")
        ).first() is None

    valid_session_id = uuid4()
    created_session_at = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    expires_at = datetime(2024, 1, 9, 3, 4, 5, tzinfo=timezone.utc)
    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app.sessions "
                "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
            ),
            {
                "id": valid_session_id,
                "user_id": owner_id,
                "token_hash": b"s" * 32,
                "created_at": created_session_at,
                "last_seen_at": created_session_at,
                "expires_at": expires_at,
            },
        )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.sessions "
                    "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                    "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
                ),
                {
                    "id": uuid4(),
                    "user_id": owner_id,
                    "token_hash": b"s" * 31,
                    "created_at": created_session_at,
                    "last_seen_at": created_session_at,
                    "expires_at": expires_at,
                },
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.sessions "
                    "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                    "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
                ),
                {
                    "id": uuid4(),
                    "user_id": uuid4(),
                    "token_hash": b"u" * 32,
                    "created_at": created_session_at,
                    "last_seen_at": created_session_at,
                    "expires_at": expires_at,
                },
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.sessions "
                    "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                    "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
                ),
                {
                    "id": uuid4(),
                    "user_id": owner_id,
                    "token_hash": b"s" * 32,
                    "created_at": created_session_at,
                    "last_seen_at": created_session_at,
                    "expires_at": expires_at,
                },
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.users "
                    "(id, email, email_normalized, password_hash) "
                    "VALUES (:id, 'Different@example.com', 'legacy.owner@example.com', :password_hash)"
                ),
                {"id": uuid4(), "password_hash": legacy_hash},
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.projects "
                    "(id, name, description, status, sort_order) "
                    "VALUES ('phase3-null-owner', 'Null owner', 'Null owner description.', 'planning', 101)"
                )
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.sessions "
                    "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                    "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
                ),
                {
                    "id": uuid4(),
                    "user_id": owner_id,
                    "token_hash": b"e" * 32,
                    "created_at": expires_at,
                    "last_seen_at": expires_at,
                    "expires_at": created_session_at,
                },
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM app.users WHERE id = :owner_id"),
                {"owner_id": owner_id},
            )

    with pytest.raises(IntegrityError):
        with runtime_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.projects "
                    "(id, name, description, status, sort_order, owner_id) "
                    "VALUES (:id, 'Invalid owner', 'Invalid owner description.', 'planning', 100, :owner_id)"
                ),
                {"id": "phase3-invalid-owner", "owner_id": uuid4()},
            )

    temporary_user_id = uuid4()
    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app.users "
                "(id, email, email_normalized, password_hash) "
                "VALUES (:id, 'temporary@example.com', 'temporary@example.com', :password_hash)"
            ),
            {"id": temporary_user_id, "password_hash": legacy_hash},
        )
        connection.execute(
            text(
                "INSERT INTO app.sessions "
                "(id, user_id, token_hash, created_at, last_seen_at, expires_at) "
                "VALUES (:id, :user_id, :token_hash, :created_at, :last_seen_at, :expires_at)"
            ),
            {
                "id": uuid4(),
                "user_id": temporary_user_id,
                "token_hash": b"t" * 32,
                "created_at": created_session_at,
                "last_seen_at": created_session_at,
                "expires_at": expires_at,
            },
        )
    with runtime_engine.begin() as connection:
        connection.execute(text("DELETE FROM app.users WHERE id = :id"), {"id": temporary_user_id})
        assert connection.execute(
            text("SELECT count(*) FROM app.sessions WHERE user_id = :id"),
            {"id": temporary_user_id},
        ).scalar_one() == 0

    with runtime_engine.begin() as connection:
        connection.execute(text("DELETE FROM app.projects WHERE id = 'phase3-legacy-project'"))
        assert connection.execute(
            text("SELECT count(*) FROM app.tasks WHERE id = 'phase3-legacy-task'")
        ).scalar_one() == 0
        connection.execute(text("DELETE FROM app.users WHERE id = :id"), {"id": owner_id})
        assert connection.execute(
            text("SELECT count(*) FROM app.sessions WHERE user_id = :id"),
            {"id": owner_id},
        ).scalar_one() == 0

    assert Base.metadata.tables["app.projects"].c.owner_id.nullable is False
    assert Base.metadata.tables["app.sessions"].c.token_hash.type.length == 32

    drift_check = _run_alembic(settings, "check")
    assert drift_check.returncode == 0, drift_check.stdout + drift_check.stderr

    with migration_engine.connect() as connection:
        assert connection.execute(
            text("SELECT tableowner FROM pg_tables WHERE schemaname = 'app' AND tablename = 'users'")
        ).scalar_one() == "task_manager_test_migration"
        assert connection.execute(
            text("SELECT tableowner FROM pg_tables WHERE schemaname = 'app' AND tablename = 'sessions'")
        ).scalar_one() == "task_manager_test_migration"
    with runtime_engine.connect() as connection:
        assert connection.execute(
            text("SELECT has_table_privilege(current_user, 'app.users', 'SELECT,INSERT,UPDATE,DELETE')")
        ).scalar_one() is True
        assert connection.execute(
            text("SELECT has_table_privilege(current_user, 'app.sessions', 'SELECT,INSERT,UPDATE,DELETE')")
        ).scalar_one() is True
        assert connection.execute(
            text("SELECT has_table_privilege(current_user, 'app.alembic_version', 'SELECT')")
        ).scalar_one() is False
