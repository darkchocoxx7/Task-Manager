"""Provision the isolated PostgreSQL database and roles used by Phase 6 tests.

This script never drops a database, schema, volume, or table. It creates or
updates only the explicitly named test database and test roles, then writes the
ignored .env.test file without printing credential values.
"""

from __future__ import annotations

import secrets
from pathlib import Path

import psycopg
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL
from psycopg import sql


ROOT = Path(__file__).resolve().parents[1]
TEST_ENV_PATH = ROOT / ".env.test"
EXPECTED_DATABASE = "task_manager_test"
EXPECTED_MIGRATION_ROLE = "task_manager_test_migration"
EXPECTED_RUNTIME_ROLE = "task_manager_test_runtime"


class ProvisionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", TEST_ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_db: str
    postgres_port: int = Field(default=5432, gt=0, le=65535)
    postgres_bootstrap_user: str
    postgres_bootstrap_password: str
    postgres_migration_user: str
    postgres_runtime_user: str
    test_database_name: str = EXPECTED_DATABASE
    test_database_migration_user: str = EXPECTED_MIGRATION_ROLE
    test_database_runtime_user: str = EXPECTED_RUNTIME_ROLE
    test_database_migration_password: str | None = None
    test_database_runtime_password: str | None = None


def _password(existing: str | None) -> str:
    return existing or secrets.token_urlsafe(32)


def _url(*, user: str, password: str, database: str, port: int) -> str:
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=password,
        host="127.0.0.1",
        port=port,
        database=database,
    ).render_as_string(hide_password=False)


def _psycopg_url(*, user: str, password: str, database: str, port: int) -> str:
    return URL.create(
        "postgresql",
        username=user,
        password=password,
        host="127.0.0.1",
        port=port,
        database=database,
    ).render_as_string(hide_password=False)


def _ensure_role(connection: psycopg.Connection, role: str, password: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
        exists = cursor.fetchone() is not None
        if not exists:
            cursor.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal(password))
            )
        else:
            cursor.execute(
                sql.SQL(
                    "ALTER ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                ).format(sql.Identifier(role), sql.Literal(password))
            )


def _ensure_database(connection: psycopg.Connection, database: str, owner: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
        if cursor.fetchone() is None:
            cursor.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}")
                .format(sql.Identifier(database), sql.Identifier(owner))
            )
        else:
            cursor.execute(
                sql.SQL("ALTER DATABASE {} OWNER TO {}")
                .format(sql.Identifier(database), sql.Identifier(owner))
            )
        cursor.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC")
            .format(sql.Identifier(database))
        )
        cursor.execute(
            sql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {} TO {}")
            .format(sql.Identifier(database), sql.Identifier(owner))
        )
        cursor.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}")
            .format(sql.Identifier(database), sql.Identifier(EXPECTED_RUNTIME_ROLE))
        )


def _configure_schema(
    connection: psycopg.Connection,
    migration_role: str,
    runtime_role: str,
) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION {}")
            .format(sql.Identifier(migration_role))
        )
        cursor.execute(
            sql.SQL("ALTER SCHEMA app OWNER TO {}")
            .format(sql.Identifier(migration_role))
        )
        cursor.execute("REVOKE ALL ON SCHEMA app FROM PUBLIC")
        cursor.execute(
            sql.SQL("GRANT USAGE ON SCHEMA app TO {}")
            .format(sql.Identifier(runtime_role))
        )
        cursor.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA app "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
            ).format(sql.Identifier(migration_role), sql.Identifier(runtime_role))
        )
        cursor.execute(
            sql.SQL(
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA app "
                "GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}"
            ).format(sql.Identifier(migration_role), sql.Identifier(runtime_role))
        )


def _write_test_environment(settings: ProvisionSettings, migration_password: str, runtime_password: str) -> None:
    migration_url = _url(
        user=settings.test_database_migration_user,
        password=migration_password,
        database=settings.test_database_name,
        port=settings.postgres_port,
    )
    runtime_url = _url(
        user=settings.test_database_runtime_user,
        password=runtime_password,
        database=settings.test_database_name,
        port=settings.postgres_port,
    )
    contents = "\n".join(
        [
            f"TEST_DATABASE_NAME={settings.test_database_name}",
            f"TEST_DATABASE_MIGRATION_USER={settings.test_database_migration_user}",
            f"TEST_DATABASE_MIGRATION_PASSWORD={migration_password}",
            f"TEST_DATABASE_RUNTIME_USER={settings.test_database_runtime_user}",
            f"TEST_DATABASE_RUNTIME_PASSWORD={runtime_password}",
            f"TEST_DATABASE_MIGRATION_URL={migration_url}",
            f"TEST_DATABASE_RUNTIME_URL={runtime_url}",
            "",
        ]
    )
    TEST_ENV_PATH.write_text(contents, encoding="utf-8", newline="\n")


def main() -> None:
    settings = ProvisionSettings()
    if settings.test_database_name != EXPECTED_DATABASE:
        raise SystemExit("Refusing to provision a database other than task_manager_test.")
    if settings.test_database_migration_user != EXPECTED_MIGRATION_ROLE:
        raise SystemExit("Refusing to provision an unexpected test migration role.")
    if settings.test_database_runtime_user != EXPECTED_RUNTIME_ROLE:
        raise SystemExit("Refusing to provision an unexpected test runtime role.")
    if settings.test_database_name == settings.postgres_db:
        raise SystemExit("Refusing to use the development database as the test database.")
    if settings.test_database_migration_user in {
        settings.postgres_migration_user,
        settings.postgres_runtime_user,
    } or settings.test_database_runtime_user in {
        settings.postgres_migration_user,
        settings.postgres_runtime_user,
    }:
        raise SystemExit("Refusing to reuse a development database role.")

    migration_password = _password(settings.test_database_migration_password)
    runtime_password = _password(settings.test_database_runtime_password)
    maintenance_url = _psycopg_url(
        user=settings.postgres_bootstrap_user,
        password=settings.postgres_bootstrap_password,
        database="postgres",
        port=settings.postgres_port,
    )
    with psycopg.connect(maintenance_url, autocommit=True) as connection:
        _ensure_role(connection, settings.test_database_migration_user, migration_password)
        _ensure_role(connection, settings.test_database_runtime_user, runtime_password)
        _ensure_database(connection, settings.test_database_name, settings.test_database_migration_user)

    test_admin_url = _psycopg_url(
        user=settings.postgres_bootstrap_user,
        password=settings.postgres_bootstrap_password,
        database=settings.test_database_name,
        port=settings.postgres_port,
    )
    with psycopg.connect(test_admin_url, autocommit=True) as connection:
        _configure_schema(
            connection,
            settings.test_database_migration_user,
            settings.test_database_runtime_user,
        )

    _write_test_environment(settings, migration_password, runtime_password)
    print("Provisioned isolated task_manager_test database and test roles.")
    print("Wrote ignored .env.test without displaying credential values.")


if __name__ == "__main__":
    main()
