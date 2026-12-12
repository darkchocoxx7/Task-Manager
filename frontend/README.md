# Task Manager frontend

The frontend is a Next.js App Router application using TypeScript, Tailwind
CSS, a `src/` directory, and the `@/*` import alias.

## Setup

```powershell
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

## Environment

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

This value is only the public FastAPI base URL used by the health check. It is
not a place for secrets. `.env.local` is ignored by Git; `.env.example` is safe
to commit.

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
- `src/features/workspace/`: shared types, mock data, repository, localStorage,
  and React context
- `src/features/projects/`: projects listing and project detail presentation
- `src/features/dashboard/`: dashboard presentation and loading/empty states
- `src/features/health/`: typed backend health service and connectivity UI
- `src/lib/api-client.ts`: centralized native Fetch client

Project and task changes are local demo mutations only. They are persisted in
the browser and are never sent to the backend. Authentication is not
implemented; the login page is a UI foundation only.
