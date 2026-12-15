# Repository guidance for AI coding assistants

## Project architecture

- `app/` contains the FastAPI backend. Keep backend business logic small and
  explicit; health, authentication, ownership-scoped project/task, and
  workspace import APIs are part of the current Version 4 release.
- `frontend/src/app/` contains Next.js routes and the shared workspace layout.
- `frontend/src/components/` contains reusable UI primitives, shell, modal,
  form controls, and notifications.
- `frontend/src/features/workspace/` is the shared domain layer for project and
  task types, API contracts, derived metrics, repository mutations, the
  explicit legacy LocalStorage migration workflow, and React context.
- `frontend/src/features/dashboard/`, `projects/`, `health/`, and `auth/`
  contain feature-specific presentation and logic.
- `frontend/src/lib/` contains cross-feature utilities such as the typed Fetch
  client.

## Conventions

- Inspect existing architecture before editing.
- Prefer TypeScript interfaces and discriminated string unions for domain data.
- Keep mutations in the workspace repository/context rather than duplicating
  data operations in route components.
- Use reusable components and the centralized CSS variables/Tailwind tokens in
  `frontend/src/app/globals.css`.
- Preserve responsive layouts, accessible labels, keyboard behavior, focus
  states, and reduced-motion behavior.
- Use native `fetch` through `frontend/src/lib/api-client.ts`; do not add Axios
  or other dependencies without a clear need.

## Development and verification

From `frontend/`:

```powershell
npm install
npm run dev
npm run lint
npm run build
```

From the repository root with the virtual environment active:

```powershell
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -c "from app.main import app; print(app.title)"
python -m pip check
```

Report whether browser interaction tests were actually run. Do not claim a
visual or end-to-end check that was not performed.

## Security and scope

- Never implement fake authentication or claim login success without a real
  backend contract.
- Never store passwords, credentials, authentication tokens, API keys, or
  secrets in localStorage or `NEXT_PUBLIC_*` variables.
- Keep demo localStorage data separate from future server persistence; never
  upload local demo data automatically.
- Authentication and authorization are now implemented for Version 4. Keep
  FastAPI as the authoritative security boundary and do not add unrelated
  identity features or production deployment work.
- The Version 4 API and frontend remain local-development-only. Do not expose
  them publicly or claim unrestricted production readiness.
- Preserve explicit CORS origins and avoid wildcard or unnecessary credentialed
  cross-origin requests.
- Do not commit, push, tag, reset, or rewrite Git history without explicit
  user approval.
- Avoid unnecessary dependencies and large architectural rewrites.
- Report verification limitations and significant security concerns honestly.
