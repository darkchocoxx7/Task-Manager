"""Run one guarded Alembic upgrade against an explicitly named isolated DB."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.database_target import DatabaseTarget, verify_migration_connection


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--expected-role", required=True)
    parser.add_argument("--from-revision", required=True)
    parser.add_argument("--to-revision", required=True)
    args = parser.parse_args()

    if args.database == "task_manager":
        raise SystemExit("Refusing isolated rehearsal against task_manager.")

    settings = get_settings()
    migration_url = make_url(settings.database_migration_url)
    runtime_url = make_url(settings.database_runtime_url)
    if migration_url.username != args.expected_role:
        raise SystemExit("Configured migration role does not match the expected role.")
    isolated_migration_url = migration_url.set(database=args.database)
    isolated_runtime_url = runtime_url.set(database=args.database)
    target = DatabaseTarget(
        database=args.database,
        role=args.expected_role,
        revision=args.from_revision,
        isolated_rehearsal=True,
    )
    engine = create_engine(isolated_migration_url)
    try:
        with engine.connect() as connection:
            verify_migration_connection(connection, target)
    finally:
        engine.dispose()

    child_env = os.environ.copy()
    child_env.update(
        {
            "DATABASE_MIGRATION_URL": isolated_migration_url.render_as_string(hide_password=False),
            "DATABASE_RUNTIME_URL": isolated_runtime_url.render_as_string(hide_password=False),
            "MIGRATION_EXPECTED_DATABASE": args.database,
            "MIGRATION_EXPECTED_ROLE": args.expected_role,
            "MIGRATION_EXPECTED_REVISION": args.from_revision,
            "MIGRATION_TARGET_MODE": "isolated_rehearsal",
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", args.to_revision],
        cwd=ROOT,
        env=child_env,
        check=False,
    )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
