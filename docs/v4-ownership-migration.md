# Version 4 ownership migration runbook

This runbook documents the controlled V3-to-V4 rollout. The development
rollout is complete; use the sequence below for another explicitly approved
V3 database or for recovery review. Never run it against an unintended target.

## Safety prerequisites

- Take and verify a PostgreSQL backup before the controlled rollout.
- Schedule application downtime. The application must not remain available
  while a transitional schema is being backfilled.
- Verify the intended target with `SELECT current_database(), current_user`.
- Every migration command must receive explicit
  `MIGRATION_EXPECTED_DATABASE`, `MIGRATION_EXPECTED_ROLE`, and
  `MIGRATION_EXPECTED_REVISION` values. Alembic refuses to run when any is
  missing or does not match the live connection.
- Confirm the target is the intended development or deployment database, not a
  production database and not an isolated test database.
- Keep migration credentials separate from runtime credentials.
- Do not place passwords in migration files, shell history, or command-line
  arguments.

## Controlled migration sequence

The following commands describe the controlled sequence. They require explicit
approval and a verified backup for the selected database.

1. Stop application traffic and verify the database target. These commands are
   procedure; do not run them until the authenticated application is ready and
   rollout is explicitly approved:

   ```powershell
   $env:MIGRATION_EXPECTED_DATABASE = "task_manager"
   $env:MIGRATION_EXPECTED_ROLE = "task_manager_migration"
   $env:MIGRATION_EXPECTED_REVISION = "5e5a51b25895"
   $env:MIGRATION_TARGET_MODE = "controlled_rollout"
   .\.venv\Scripts\python.exe -m scripts.verify_database_target `
     --expected-database task_manager `
     --expected-role task_manager_migration `
     --expected-revision 5e5a51b25895
   ```

   Do not construct database URLs with PowerShell string replacement. The
   isolated rehearsal wrapper uses SQLAlchemy URL parsing and `.set()`.

2. Apply Revision A, `9f2a6c7d8e10`, using the migration role:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade 9f2a6c7d8e10
   ```

   Revision A creates `app.users` and `app.sessions`, and adds nullable
   `app.projects.owner_id`. It does not assign existing records.

3. Provision or select the designated account explicitly with the runtime DML
   role:

   ```powershell
   .\.venv\Scripts\python.exe -m app.scripts.assign_legacy_owner `
     --email owner@example.com `
     --create-account `
     --expected-database task_manager `
     --expected-runtime-role task_manager_runtime `
     --expected-migration-role task_manager_migration `
     --expected-revision 9f2a6c7d8e10
   ```

   The command prompts for and confirms a password using `getpass`. It never
   accepts a password argument and never creates a session. Existing accounts
   require explicit email selection and are never silently reset.

4. Apply Revision B:

   ```powershell
   $env:MIGRATION_EXPECTED_REVISION = "9f2a6c7d8e10"
   .\.venv\Scripts\python.exe -m scripts.verify_database_target `
     --expected-database task_manager `
     --expected-role task_manager_migration `
     --expected-revision 9f2a6c7d8e10
   .\.venv\Scripts\python.exe -m alembic upgrade a0b3c4d5e6f7
   ```

   Revision B refuses to continue if any project remains unowned. It never
   creates an account, deletes a project, or chooses an owner automatically.

5. Verify the final revision, project ownership counts, preserved IDs,
   timestamps, ordering values, and task relationships before deploying the
   authenticated application.

## Failure and recovery

The owner provisioning and backfill run in one transaction. A failure rolls
back both a newly created account and ownership updates. A rerun after rollback
is safe. A rerun after success finds the explicitly selected account, verifies
that all existing ownership belongs to it, and makes no changes.

If any project already belongs to another account, the command stops without
overwriting it. Investigate the conflict and obtain an explicit recovery plan;
do not force the assignment.

Revision B is transactional on PostgreSQL. If its precondition fails, the
`NOT NULL` change is not applied. Revision A's downgrade is guarded and refuses
to remove authentication schema while users, sessions, or ownership data exist.

If Revision A must be reverted before any account, session, or ownership data
exists, first stop all application traffic and verify the same migration
connection reports database `task_manager`, role `task_manager_migration`, and
revision `9f2a6c7d8e10`. Then set
`MIGRATION_EXPECTED_REVISION=9f2a6c7d8e10`, run the read-only target verifier,
and execute exactly:

```powershell
.\.venv\Scripts\python.exe -m alembic downgrade 5e5a51b25895
```

Verify revision `5e5a51b25895`, the original V3 tables and privileges, and the
project/task row counts afterward. Never bypass the target verifier or use a
PowerShell URL substitution to choose the database.

## Fresh installations

Fresh installations can upgrade directly to `head`: the initial project table
is empty, Revision A adds the authentication schema, and Revision B verifies
that there are no unowned projects before enforcing `owner_id NOT NULL`.

## Test isolation

Verification uses only the explicitly named `task_manager_test`
database and its separate migration/runtime roles. The development database,
its roles, and its Docker volume are not used or modified by the test workflow.
