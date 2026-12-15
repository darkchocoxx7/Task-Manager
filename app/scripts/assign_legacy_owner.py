"""Provision and explicitly assign the owner of preserved V3 projects.

This command uses the runtime DML role and is intentionally separate from the
HTTP application. It does not create a login session and never accepts a
password as a command-line argument.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from getpass import GetPassWarning, getpass
import warnings
from uuid import UUID

from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.identity import EmailIdentityError, validate_email_identity
from app.core.passwords import PasswordPolicyError, hash_password, validate_registration_password
from app.core.database_target import (
    DatabaseTarget,
    verify_connection_identity,
    verify_runtime_and_revision_targets,
)
from app.db.session import get_migration_engine, get_runtime_engine
from app.models import Project, User
from app.services.ordering import PROJECT_ORDER_LOCK_KEY, acquire_order_lock


LEGACY_OWNER_ASSIGNMENT_LOCK_KEY = 721_901_003


class LegacyOwnerAssignmentError(RuntimeError):
    """Raised when legacy-owner assignment cannot safely proceed."""


@dataclass(frozen=True, slots=True)
class AssignmentReport:
    user_id: UUID
    created_user: bool
    project_count: int
    assigned_count: int
    already_assigned: bool


def _read_secure_password(prompt: str) -> str:
    """Read a password only when hidden terminal input is available."""

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            return getpass(prompt)
    except (GetPassWarning, EOFError, OSError) as exc:
        raise LegacyOwnerAssignmentError(
            "Secure password entry is unavailable; refusing to continue."
        ) from exc


def _schema_prepared(engine) -> None:
    inspector = inspect(engine)
    if not inspector.has_table("users", schema="app"):
        raise LegacyOwnerAssignmentError(
            "Authentication schema is not prepared. Apply migration Revision A first."
        )
    if not inspector.has_table("projects", schema="app"):
        raise LegacyOwnerAssignmentError("The app.projects table is unavailable.")
    project_columns = {column["name"] for column in inspector.get_columns("projects", schema="app")}
    if "owner_id" not in project_columns:
        raise LegacyOwnerAssignmentError(
            "Project ownership is not prepared. Apply migration Revision A first."
        )


def _project_counts(session: Session) -> tuple[int, int, int]:
    total = int(session.scalar(select(func.count()).select_from(Project)) or 0)
    unowned = int(session.scalar(select(func.count()).select_from(Project).where(Project.owner_id.is_(None))) or 0)
    owned = total - unowned
    return total, unowned, owned


def _lock_assignment_scope(session: Session) -> None:
    # Take the existing project-order lock first, then block V3/V4 project DML
    # while the ownership assumption is checked and the backfill is committed.
    acquire_order_lock(session, PROJECT_ORDER_LOCK_KEY)
    acquire_order_lock(session, LEGACY_OWNER_ASSIGNMENT_LOCK_KEY)
    session.execute(text("LOCK TABLE app.projects IN SHARE ROW EXCLUSIVE MODE"))


def assign_legacy_owner(
    session: Session,
    owner_email: str,
    password_hash: str | None = None,
    target: DatabaseTarget | None = None,
) -> AssignmentReport:
    """Atomically provision a selected account and assign all unowned projects.

    ``password_hash`` is an internal noninteractive seam for tests and trusted
    callers. The CLI obtains it only after interactive password confirmation and
    validation, before opening the assignment transaction.
    """

    identity = validate_email_identity(owner_email)
    with session.begin():
        if target is not None:
            verify_connection_identity(session.connection(), target)
        _lock_assignment_scope(session)

        user = session.scalar(
            select(User).where(User.email_normalized == identity.account_key)
        )
        existing_owner_ids = set(
            session.scalars(
                select(Project.owner_id)
                .where(Project.owner_id.is_not(None))
                .distinct()
            ).all()
        )

        if user is None and existing_owner_ids:
            raise LegacyOwnerAssignmentError(
                "Projects already have ownership belonging to another account; "
                "refusing to create or reassign an owner."
            )

        created_user = False
        if user is None:
            if not password_hash:
                raise LegacyOwnerAssignmentError(
                    "The selected account does not exist. Provide a validated password "
                    "through the trusted provisioning workflow."
                )
            user = User(
                email=identity.normalized,
                email_normalized=identity.account_key,
                password_hash=password_hash,
            )
            session.add(user)
            session.flush()
            created_user = True

        if any(owner_id != user.id for owner_id in existing_owner_ids):
            raise LegacyOwnerAssignmentError(
                "Projects already have ownership belonging to another account; "
                "refusing to overwrite it."
            )

        before_total, before_unowned, _ = _project_counts(session)
        update_result = session.execute(
            text(
                "UPDATE app.projects "
                "SET owner_id = :owner_id "
                "WHERE owner_id IS NULL"
            ),
            {"owner_id": user.id},
        )
        assigned_count = max(0, int(update_result.rowcount or 0))

        after_total, after_unowned, after_owned = _project_counts(session)
        if (
            after_total != before_total
            or after_unowned != 0
            or after_owned != after_total
            or before_unowned < assigned_count
        ):
            raise LegacyOwnerAssignmentError(
                "Ownership verification failed; the transaction will be rolled back."
            )

        return AssignmentReport(
            user_id=user.id,
            created_user=created_user,
            project_count=after_total,
            assigned_count=assigned_count,
            already_assigned=assigned_count == 0,
        )


def _prompt_confirmation(project_count: int) -> bool:
    response = input(
        f"Assign {project_count} existing project(s) to the selected account? "
        "Type ASSIGN LEGACY OWNER to continue: "
    )
    return response == "ASSIGN LEGACY OWNER"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Explicitly provision and assign the V3 legacy project owner."
    )
    parser.add_argument("--email", help="Existing or new designated owner email address.")
    parser.add_argument(
        "--create-account",
        action="store_true",
        help="Permit provisioning a new designated owner when the email is not found.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Accept the explicit ownership confirmation without an interactive phrase.",
    )
    parser.add_argument("--expected-database", required=True)
    parser.add_argument("--expected-runtime-role", required=True)
    parser.add_argument("--expected-migration-role", required=True)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--isolated-rehearsal", action="store_true")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    engine = get_runtime_engine()
    migration_engine = get_migration_engine()
    target = DatabaseTarget(
        database=args.expected_database,
        role=args.expected_runtime_role,
        revision=args.expected_revision,
        isolated_rehearsal=args.isolated_rehearsal,
    )
    try:
        verify_runtime_and_revision_targets(
            engine,
            migration_engine,
            target,
            expected_revision_role=args.expected_migration_role,
        )
        _schema_prepared(engine)
        owner_email = args.email or input("Designated owner email: ")
        identity = validate_email_identity(owner_email)

        with Session(engine, autoflush=False, expire_on_commit=False) as session:
            user = session.scalar(
                select(User).where(User.email_normalized == identity.account_key)
            )
            project_count, unowned_count, _ = _project_counts(session)

        password_hash: str | None = None
        if user is None:
            if not args.create_account:
                raise LegacyOwnerAssignmentError(
                    "No account matches the selected email. Re-run with --create-account "
                    "to provision it explicitly."
                )
            password = _read_secure_password("New owner password: ")
            confirmation = _read_secure_password("Confirm new owner password: ")
            if password != confirmation:
                raise LegacyOwnerAssignmentError("Password confirmation did not match.")
            validate_registration_password(password)
            # Hash before the transaction acquires the project table lock.
            password_hash = hash_password(password)

        if unowned_count and not args.yes and not _prompt_confirmation(unowned_count):
            raise LegacyOwnerAssignmentError("Ownership assignment was not confirmed.")
        if unowned_count == 0 and project_count:
            print("No unowned projects require assignment; verifying selected ownership.")

        with Session(engine, autoflush=False, expire_on_commit=False) as session:
            report = assign_legacy_owner(session, identity.normalized, password_hash, target)

        action = "created and assigned" if report.created_user else (
            "verified without changes" if report.already_assigned else "assigned"
        )
        print(
            f"Legacy owner {action}; projects={report.project_count}, "
            f"newly_assigned={report.assigned_count}."
        )
        return 0
    except (EmailIdentityError, PasswordPolicyError, LegacyOwnerAssignmentError) as exc:
        print(f"Legacy owner workflow stopped: {exc}")
        return 2
    except IntegrityError:
        print("Legacy owner workflow stopped: database state was unchanged after a constraint conflict.")
        return 2
    except (SQLAlchemyError, OSError):
        print("Legacy owner workflow stopped: database is unavailable or the operation failed safely.")
        return 2
    finally:
        engine.dispose()
        migration_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
