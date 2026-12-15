"""Fail-closed verification for a configured Alembic database target.

This command is intentionally read-only. It verifies the database and role
reported by the same migration connection that a subsequent Alembic command
would use. Callers must provide the expected identity and revision explicitly;
there is no fallback to the repository's development configuration.
"""

from __future__ import annotations

import argparse
from typing import NoReturn

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.database_target import DatabaseTarget, verify_migration_connection


def _fail(message: str) -> NoReturn:
    raise SystemExit(f"Database target verification failed: {message}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-database", required=True)
    parser.add_argument("--expected-role", required=True)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--isolated-rehearsal", action="store_true")
    parser.add_argument(
        "--require-empty",
        action="store_true",
        help="Also require zero users, sessions, projects, and tasks.",
    )
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    settings = get_settings()
    configured_url = make_url(settings.database_migration_url)
    if configured_url.database != args.expected_database:
        _fail("configured database does not match the explicitly expected database")
    if configured_url.username != args.expected_role:
        _fail("configured username does not match the explicitly expected role")

    target = DatabaseTarget(
        database=args.expected_database,
        role=args.expected_role,
        revision=args.expected_revision,
        isolated_rehearsal=args.isolated_rehearsal,
    )
    engine = create_engine(settings.database_migration_url)
    try:
        with engine.connect() as connection:
            try:
                verify_migration_connection(connection, target)
            except Exception as exc:
                _fail(str(exc))

            if args.require_empty:
                from sqlalchemy import text

                counts = connection.execute(text(
                        "SELECT "
                        "(SELECT count(*) FROM app.users), "
                        "(SELECT count(*) FROM app.sessions), "
                        "(SELECT count(*) FROM app.projects), "
                        "(SELECT count(*) FROM app.tasks)"
                    )).one()
                if counts != (0, 0, 0, 0):
                    _fail("target contains data despite --require-empty")
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - connection failures are environment-specific
        _fail(f"target could not be verified safely ({type(exc).__name__})")
    finally:
        engine.dispose()

    print(
        f"Verified database={args.expected_database} role={args.expected_role} "
        f"revision={args.expected_revision}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
