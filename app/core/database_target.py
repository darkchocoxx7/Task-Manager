"""Fail-closed database target verification for destructive workflows."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError


class DatabaseTargetError(RuntimeError):
    """Raised when a database operation targets an unexpected database."""


@dataclass(frozen=True, slots=True)
class DatabaseTarget:
    database: str
    role: str
    revision: str
    isolated_rehearsal: bool = False

    def validate_configuration(self) -> None:
        if not self.database or not self.role or not self.revision:
            raise DatabaseTargetError(
                "expected database, role, and starting revision are required."
            )
        if self.isolated_rehearsal and self.database == "task_manager":
            raise DatabaseTargetError(
                "isolated rehearsal refuses the actual task_manager database."
            )


def verify_connection_identity(connection: Connection, target: DatabaseTarget) -> None:
    target.validate_configuration()
    actual_database, actual_role = connection.execute(
        text("SELECT current_database(), current_user")
    ).one()
    if (actual_database, actual_role) != (target.database, target.role):
        raise DatabaseTargetError(
            "live database identity does not match the explicitly expected target."
        )


def verify_revision(connection: Connection, target: DatabaseTarget) -> None:
    target.validate_configuration()
    version_table_exists = connection.execute(
        text("SELECT to_regclass('app.alembic_version') IS NOT NULL")
    ).scalar_one()
    if not version_table_exists:
        if target.revision == "base":
            return
        raise DatabaseTargetError("Alembic version table is missing.")
    current_revision = connection.execute(
        text("SELECT version_num FROM app.alembic_version")
    ).scalar_one_or_none()
    if current_revision != target.revision:
        raise DatabaseTargetError(
            f"current revision {current_revision!r} does not match the expected starting revision."
        )


def verify_migration_connection(connection: Connection, target: DatabaseTarget) -> None:
    """Verify identity and revision on the exact Alembic connection."""

    verify_connection_identity(connection, target)
    verify_revision(connection, target)


def verify_runtime_and_revision_targets(
    runtime_engine: Engine,
    revision_engine: Engine,
    target: DatabaseTarget,
    *,
    expected_revision_role: str,
) -> None:
    """Verify a runtime DML connection and a migration-role revision connection."""

    target.validate_configuration()
    if not expected_revision_role:
        raise DatabaseTargetError("the expected migration role is required.")
    try:
        with runtime_engine.connect() as runtime_connection:
            verify_connection_identity(runtime_connection, target)
        with revision_engine.connect() as revision_connection:
            revision_database, revision_role = revision_connection.execute(
                text("SELECT current_database(), current_user")
            ).one()
            if (revision_database, revision_role) != (
                target.database,
                expected_revision_role,
            ):
                raise DatabaseTargetError(
                    "revision connection identity does not match the explicitly expected target."
                )
            verify_revision(revision_connection, target)
    except DatabaseTargetError:
        raise
    except SQLAlchemyError as exc:
        raise DatabaseTargetError("database target could not be verified safely.") from exc
