# Task Manager

Task Manager is a local-development task workspace built with FastAPI and
Next.js. Version 4 adds first-party authentication, PostgreSQL-backed sessions,
CSRF protection, and account-isolated project and task workspaces while
preserving the explicit migration path from the Version 2 browser workspace.

## Release status

- Version 1: FastAPI foundation with `GET /health`.
- Version 2: Next.js workspace, project/task UI, and LocalStorage persistence.
- Version 3: PostgreSQL, SQLAlchemy 2.x, Alembic, REST APIs, automated tests,
  API-backed frontend persistence, and explicit V2 LocalStorage migration.
- Version 4: Argon2id authentication, server-side sessions, CSRF protection,
  ownership authorization, account-isolated workspaces, and authenticated
  frontend integration.

This remains local-development software. Production use requires HTTPS,
secure cookie configuration, persistent secret management, and additional
operational hardening. Registration is enabled only through explicit
development configuration.

## Technology stack

- Backend: Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, Psycopg 3
- Database: PostgreSQL 17 through Docker Compose
- Migrations: Alembic
- Frontend: Next.js App Router, React, TypeScript, Tailwind CSS
- API transport: native Fetch API through a typed client

## Repository architecture

```text
app/                         FastAPI routes, settings, database, models, services
alembic/                     Migration environment and reviewed revisions
docker/postgres/init/        Local role and schema bootstrap SQL
docs/                        PostgreSQL, API, and ORM development guidance
frontend/src/app/            Next.js routes and workspace layout
frontend/src/components/     Reusable UI primitives and application shell
frontend/src/features/       Dashboard, projects, health, auth, and workspace
frontend/src/lib/            Cross-feature utilities, including API client
tests/                       PostgreSQL-backed backend integration tests
frontend/tests/               Frontend transport, mapping, and migration tests
```

## Windows setup

From the repository root, create and activate the backend environment:

```powershell
& 'C:\Program Files\Python311\python.exe' -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env`, replace only the local placeholder database
passwords, and generate a persistent local `CSRF_SECRET`. `.env` is ignored by
Git. For a fresh database, set the explicit migration target variables and
apply migrations:

```powershell
docker compose config --quiet
docker compose up -d postgres
$env:MIGRATION_EXPECTED_DATABASE = "task_manager"
$env:MIGRATION_EXPECTED_ROLE = "task_manager_migration"
$env:MIGRATION_EXPECTED_REVISION = "5e5a51b25895"
$env:MIGRATION_TARGET_MODE = "controlled_rollout"
.\.venv\Scripts\python.exe -m scripts.verify_database_target `
  --expected-database task_manager `
  --expected-role task_manager_migration `
  --expected-revision 5e5a51b25895
.\.venv\Scripts\python.exe -m alembic upgrade head
```

For an existing V3 database, follow
[`docs/v4-ownership-migration.md`](docs/v4-ownership-migration.md) and
provision the designated owner explicitly between the two revisions. Never
assign legacy data to the first registered account automatically.

Start FastAPI in a second terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, install and start Next.js:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://127.0.0.1:3000`. PostgreSQL development and role details are in
[`docs/postgresql-development.md`](docs/postgresql-development.md).

## Database and API checks

```powershell
Invoke-WebRequest http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8000/health/database
$env:MIGRATION_EXPECTED_DATABASE = "task_manager"
$env:MIGRATION_EXPECTED_ROLE = "task_manager_migration"
$env:MIGRATION_EXPECTED_REVISION = "a0b3c4d5e6f7"
$env:MIGRATION_TARGET_MODE = "controlled_rollout"
.\.venv\Scripts\python.exe -m scripts.verify_database_target `
  --expected-database task_manager `
  --expected-role task_manager_migration `
  --expected-revision a0b3c4d5e6f7
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

The API is documented locally by Swagger UI at `http://127.0.0.1:8000/docs`.
Project and task routes are under `/api/v1`; collection responses use bounded
offset pagination with `{items, total, limit, offset}`.

## Testing

Provision the isolated PostgreSQL test database and install test-only tools:

```powershell
.\.venv\Scripts\python.exe scripts\provision_test_database.py
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```

The fixtures fail closed unless the connected database and role match the
explicit test configuration. They never fall back to the development database.

Frontend checks run from `frontend/`:

```powershell
npm test
npm run lint
npm run build
```

## Version 4 authentication and isolation

FastAPI is the authoritative security boundary. Users authenticate with email
and password; passwords use Argon2id, and only SHA-256 digests of opaque
256-bit session tokens are stored in PostgreSQL. Raw session cookies are
HTTP-only, host-only, `SameSite=Lax`, and secure in production. Sessions expire
after seven days or 24 hours of inactivity. State-changing browser requests
require a trusted `Origin` and a session-bound HMAC CSRF token held only in
frontend memory.

Projects are owned by users and tasks inherit ownership through their project.
Foreign resources return 404, and collection totals and progress are scoped to
the authenticated account. The frontend never stores passwords, session
tokens, or CSRF tokens in browser persistence.

## Legacy LocalStorage migration

The legacy key `task-manager-v2-demo-workspace` is retained as a backup. The
ordinary authenticated workspace never imports it automatically. The migration
prompt appears only after authentication, identifies the destination account,
validates the stored payload, shows counts and limits, and requires explicit
confirmation. The backend remains authoritative for empty-workspace eligibility
and generates new server IDs while remapping task relationships.

Import is atomic through `POST /api/v1/workspace/import`. It is accepted only
for an empty database workspace, recognizes identical retries, and rejects a
different non-empty workspace without overwriting anything. After a successful
response, the frontend reads back the complete database workspace and verifies
identifiers, ordering, authoritative fields, relationships, dates, derived
names, and progress before writing the versioned SHA-256 completion marker.
The original LocalStorage value is never deleted or overwritten.

## Known limitations

- Rate limiting is process-local and is not suitable for distributed public
  deployment.
- Email verification, password recovery, MFA, OAuth, account deletion, RBAC,
  teams, and PostgreSQL row-level security are not implemented.
- Production requires HTTPS and secure cookie configuration.
- Import is limited to 500 projects, 5,000 tasks, and a 2 MiB JSON body.
- Large-payload benchmarks and scalability hardening were not performed.
- Complete workspace loading uses bounded nested requests and offset
  pagination; concurrent mutations can make a load an unstable snapshot.
- Advisory-lock contention has not been benchmarked.
- Future work may add configurable limits, bulk import optimization, and a
  scalable aggregate workspace read.

## Security

Do not put database credentials, tokens, or secrets in `NEXT_PUBLIC_*` values or
LocalStorage. FastAPI permits only explicit trusted origins and uses
credentialed CORS without wildcards; CORS is not CSRF protection. Do not expose
this local-development configuration publicly.
