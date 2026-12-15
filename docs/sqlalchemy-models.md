# SQLAlchemy model metadata

This document describes the current V4 ORM metadata. Alembic revisions remain
the authoritative mechanism for creating and changing database objects.

## Ordering

`projects.sort_order` is scoped to the workspace and preserves the V2 project
array order. `tasks.sort_order` is also scoped to the workspace: this preserves
the original V2 global task-array order even though nested API queries filter
tasks by project. Queries order by `sort_order` followed by `id` for
deterministic ties.

The models intentionally do not allocate order values. Phase 5 service
operations allocate values transaction-safely with PostgreSQL transaction-
scoped advisory locks: one stable lock key for projects and a distinct key for
tasks. Gaps after deletion are valid. A future LocalStorage import must either
preserve validated global array positions in a controlled transaction or use
the same allocation service; it must not use an unlocked `MAX(sort_order) + 1`.

## Timestamps

`created_at` and `updated_at` use timezone-aware PostgreSQL timestamps with
database-side `now()` insertion defaults. SQLAlchemy-managed updates use
`onupdate=func.now()` for `updated_at`.

Direct SQL updates outside SQLAlchemy do not automatically maintain
`updated_at`; no database trigger is introduced in this phase. A later phase
may add an explicit database-side strategy if external writers become part of
the supported architecture.

## Relationships

`Project.tasks` and `Task.project` use explicit `back_populates`. PostgreSQL
owns deletion enforcement through `ON DELETE CASCADE`; the ORM uses
`delete-orphan` and `passive_deletes=True` to remain compatible with that
database behavior. Relationships use `raise_on_sql`, so services must explicitly
load related objects when they need them instead of triggering implicit queries
during serialization.
