from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.dialects import postgresql

from app.core.config import get_settings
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
    settings = get_settings()
    configure_context(url=settings.database_migration_url)

    with context.begin_transaction():
        context.run_migrations()
        context.execute(_protect_version_table_sql() + ";")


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
        configure_context(connection=connection)

        with context.begin_transaction():
            context.run_migrations()
            _protect_existing_version_table(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
