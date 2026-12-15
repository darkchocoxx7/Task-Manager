from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.dialects import postgresql

from app.core.config import get_settings
from app.core.database_target import DatabaseTarget, verify_migration_connection
from app.db.base import Base
from app.models import Project, Task  # noqa: F401 - register model metadata


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _runtime_role_name() -> str:
    runtime_url = make_url(get_settings().database_runtime_url)
    if not runtime_url.username:
        raise RuntimeError("DATABASE_RUNTIME_URL must include a runtime username.")
    return runtime_url.username


def _quote_identifier(identifier: str) -> str:
    return postgresql.dialect().identifier_preparer.quote(identifier)


def _protect_version_table_sql() -> str:
    runtime_role = _quote_identifier(_runtime_role_name())
    return f"REVOKE ALL PRIVILEGES ON TABLE app.alembic_version FROM {runtime_role}"


def _protect_existing_version_table(connection: Connection) -> None:
    exists = connection.exec_driver_sql(
        "SELECT to_regclass('app.alembic_version') IS NOT NULL"
    ).scalar()
    if exists:
        connection.exec_driver_sql(_protect_version_table_sql())


def _expected_migration_target() -> DatabaseTarget:
    expected_database = os.getenv("MIGRATION_EXPECTED_DATABASE")
    expected_role = os.getenv("MIGRATION_EXPECTED_ROLE")
    expected_revision = os.getenv("MIGRATION_EXPECTED_REVISION")
    if not expected_database or not expected_role or not expected_revision:
        raise RuntimeError(
            "MIGRATION_EXPECTED_DATABASE, MIGRATION_EXPECTED_ROLE, and "
            "MIGRATION_EXPECTED_REVISION are required for every online migration."
        )
    return DatabaseTarget(
        database=expected_database,
        role=expected_role,
        revision=expected_revision,
        isolated_rehearsal=os.getenv("MIGRATION_TARGET_MODE") == "isolated_rehearsal",
    )


def include_object(object_, name, type_, reflected, compare_to):
    """Restrict autogeneration to application-managed objects in app."""

    if type_ == "table":
        schema = getattr(object_, "schema", None)
        if schema != "app":
            return False
        if name == "alembic_version":
            return False
        return True

    table = getattr(object_, "table", None)
    if table is not None:
        if getattr(table, "schema", None) != "app":
            return False
        if getattr(table, "name", None) == "alembic_version":
            return False

    return True


def configure_context(connection: Connection | None = None, url: str | None = None) -> None:
    options = {
        "target_metadata": target_metadata,
        "include_schemas": True,
        "include_object": include_object,
        "compare_type": True,
        "compare_server_default": True,
        "version_table": "alembic_version",
        "version_table_schema": "app",
    }
    if connection is not None:
        options["connection"] = connection
    else:
        options["url"] = url

    context.configure(**options)


def run_migrations_offline() -> None:
    raise RuntimeError(
        "Offline migrations are disabled because the database target cannot be verified."
    )


def run_migrations_online() -> None:
    settings = get_settings()
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = settings.database_migration_url
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        settings = get_settings()
        configured_url = make_url(settings.database_migration_url)
        target = _expected_migration_target()
        if configured_url.database != target.database or configured_url.username != target.role:
            raise RuntimeError(
                "Configured migration URL does not match the explicitly expected target."
            )
        verify_migration_connection(connection, target)
        # The identity and revision SELECTs above trigger SQLAlchemy autobegin.
        # End that read-only verification transaction before Alembic opens the
        # transaction that must commit the migration.
        connection.rollback()
        configure_context(connection=connection)

        with context.begin_transaction():
            context.run_migrations()
            _protect_existing_version_table(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
