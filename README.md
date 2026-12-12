# Task Manager

Task Manager is a local development prototype built incrementally with a
FastAPI backend and a Next.js frontend. Version 2 provides a functional,
local-first workspace experience while the server-side product APIs are still
planned.

## Current status

- Version 1: FastAPI foundation with `GET /health`.
- Version 2: Next.js application shell, navigation, login UI foundation,
  dashboard, project/task management, localStorage demo persistence, and
  backend health connectivity indicator. Stored demo data is runtime-validated,
  and storage failures fall back to session-only operation with a warning.
- Authentication, authorization, database persistence, and project/task REST
  APIs are not implemented.

This is not ready for public production use. Demo data is stored locally in the
browser, and the login page does not authenticate or send credentials.

## Technology stack

- Backend: Python 3.11+, FastAPI, Uvicorn
- Frontend: Next.js App Router, React, TypeScript, Tailwind CSS
- Persistence: browser localStorage for non-sensitive demo data only
- API transport: native Fetch API through a centralized typed client

## Repository architecture

```text
app/                         FastAPI application and health route
frontend/src/app/            Next.js routes and workspace layout
frontend/src/components/     Reusable UI primitives and shell components
frontend/src/features/auth/  Login UI foundation; no authentication API
frontend/src/features/health/Backend health service and indicator
frontend/src/features/workspace/Shared types, mock data, repository and state
frontend/src/features/projects/Project list and project detail presentation
frontend/src/features/dashboard/Dashboard presentation and states
frontend/src/lib/            Cross-feature utilities, including API client
```

The workspace repository currently uses mock data plus localStorage. It does
not upload demo data to FastAPI. The health service is the only frontend API
integration in this version.

## Windows setup

From the repository root, create and activate the backend environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second PowerShell terminal, install and start the frontend:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`. The backend health endpoint is available at
`http://127.0.0.1:8000/health`.

`NEXT_PUBLIC_API_URL` is a public backend base URL, not a secret. The example
defaults to `http://127.0.0.1:8000`; local overrides belong in the ignored
`frontend/.env.local` file.

## Verification commands

```powershell
cd frontend
npm run lint
npm test
npm run build
```

The production build performs TypeScript validation. From the repository root,
the backend can be checked with:

```powershell
.\.venv\Scripts\python.exe -c "from app.main import app; print(app.title)"
.\.venv\Scripts\python.exe -m pip check
```

The frontend test command uses Node's built-in test runner for workspace
repository operations and Fetch API error classification. Browser interaction
and responsive visual checks remain manual verification tasks.

## Security notes

- No passwords, authentication tokens, API keys, or secrets are stored in
  localStorage.
- Workspace data loaded from localStorage is validated for record shape,
  allowed statuses/priorities, calendar dates, unique IDs, and project/task
  relationships before it is used. Invalid data is rejected in favor of the
  starting demo workspace.
- If browser storage is unavailable or full, the workspace remains usable in
  memory and clearly indicates that changes may not survive refresh.
- FastAPI allows only the explicit local development frontend origins for the
  health request and does not enable credentialed cross-origin requests.
- Do not add secrets to `NEXT_PUBLIC_*` variables; they are exposed to the
  browser.
- Authentication, authorization, user isolation, database persistence, and
  production deployment hardening remain future work.
