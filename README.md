# Task Manager

Task Manager is a local-development task workspace built with FastAPI and
Next.js. Version 3 provides PostgreSQL-backed project and task APIs,
server-confirmed frontend persistence, and an explicit migration path from the
Version 2 browser workspace.

## Release status

- Version 1: FastAPI foundation with `GET /health`.
- Version 2: Next.js workspace, project/task UI, and LocalStorage persistence.
- Version 3: PostgreSQL, SQLAlchemy 2.x, Alembic, REST APIs, automated tests,
  API-backed frontend persistence, and explicit V2 LocalStorage migration.
- Version 4: authentication, authorization, and ownership enforcement.

This is not ready for public production use. The V3 API is unauthenticated and
must remain local-only. The login page is a UI foundation and does not
authenticate or send credentials.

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

Copy `.env.example` to `.env` and replace only the local placeholder database
passwords. `.env` is ignored by Git. Start PostgreSQL and apply migrations:

```powershell
docker compose config --quiet
docker compose up -d postgres
.\.venv\Scripts\python.exe -m alembic upgrade head
```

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

Open `http://localhost:3000`. PostgreSQL development and role details are in
[`docs/postgresql-development.md`](docs/postgresql-development.md).

## Database and API checks

```powershell
Invoke-WebRequest http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8000/health/database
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

## V2 LocalStorage migration

The legacy key `task-manager-v2-demo-workspace` is retained as a backup. The
ordinary V3 workspace never reads, writes, seeds, merges, or automatically
imports it. The migration prompt validates the stored payload, shows counts and
limits, and requires explicit confirmation.

Import is atomic through `POST /api/v1/workspace/import`. It is accepted only
for an empty database workspace, recognizes identical retries, and rejects a
different non-empty workspace without overwriting anything. After a successful
response, the frontend reads back the complete database workspace and verifies
identifiers, ordering, authoritative fields, relationships, dates, derived
names, and progress before writing the versioned SHA-256 completion marker.
The original LocalStorage value is never deleted or overwritten.

## Version 3 limitations

- The API and frontend are unauthenticated and local-development-only.
- Import is limited to 500 projects, 5,000 tasks, and a 2 MiB JSON body.
- Large-payload benchmarks and scalability hardening were not performed.
- Complete workspace loading uses bounded nested requests and offset
  pagination; concurrent mutations can make a load an unstable snapshot.
- Advisory-lock contention has not been benchmarked.
- Future work may add configurable limits, bulk import optimization, and a
  scalable aggregate workspace read.

## Security

Do not put database credentials, tokens, or secrets in `NEXT_PUBLIC_*` values or
LocalStorage. FastAPI permits only the explicit local frontend origins and does
not use credentialed wildcard CORS. V3 has no authentication or ownership
checks; do not expose it publicly until Version 4 implements those controls.
