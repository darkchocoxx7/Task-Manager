# Task Manager frontend

The frontend is a Next.js App Router application using TypeScript, Tailwind
CSS, a `src/` directory, and the `@/*` import alias.

## Setup

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://127.0.0.1:3000`.

## Environment

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
NEXT_PUBLIC_ALLOW_DEVELOPMENT_REGISTRATION=true
```

These are public frontend settings, not a place for secrets. The registration
visibility flag is only a development convenience; FastAPI remains the
authoritative registration policy. `.env.local` is ignored by Git;
`.env.example` is safe to commit.

## Available commands

```powershell
npm run dev
npm run lint
npm run build
npm start
```

## Frontend architecture

- `src/app/`: routes and the shared workspace layout
- `src/components/`: reusable shell, form, modal, button, input, and toast UI
- `src/features/workspace/`: shared types, API contracts, repository,
  migration reader, and React context
- `src/features/projects/`: projects listing and project detail presentation
- `src/features/dashboard/`: dashboard presentation and loading/empty states
- `src/features/health/`: typed backend health service and connectivity UI
- `src/lib/api-client.ts`: centralized native Fetch client

Project and task changes are persisted through the FastAPI/PostgreSQL API.
The legacy `task-manager-v2-demo-workspace` LocalStorage payload is retained
only for explicit, account-confirmed migration and is never imported
automatically. Authentication uses HTTP-only server sessions; credentials,
session cookies, CSRF tokens, and private workspace data are not persisted in
browser storage. The AuthProvider restores the backend session, obtains the
session-bound CSRF token in memory, and gates the protected workspace until
both are ready. Logout and cross-tab session changes reset account-scoped
workspace state. FastAPI remains authoritative for authentication and
authorization.

The development frontend uses `http://127.0.0.1:3000` and the backend uses
`http://127.0.0.1:8000`; keep these hostnames consistent so cookies and trusted
origins behave predictably. Development registration is only a visibility
convenience; backend configuration controls whether registration is accepted.

## Verification

```powershell
npm test
npm run lint
..\node_modules\.bin\tsc.cmd --noEmit
npm run build
npm audit --audit-level=moderate
```

Protected route pages intentionally opt out of Next.js 16 instant-navigation
validation because the client-only AuthGate must withhold workspace content
until session restoration and CSRF initialization complete. This does not
weaken authentication or render protected content before authentication.
