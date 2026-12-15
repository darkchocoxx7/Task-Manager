# Changelog

## Version 4.0.0 - Authentication, authorization, and account isolation

- Added first-party email/password authentication with Argon2id hashing,
  generic failures, bounded hashing capacity, and development-only
  registration.
- Added PostgreSQL-backed opaque-token sessions with digest-only storage,
  seven-day absolute expiry, 24-hour inactivity expiry, revocation, cleanup,
  HTTP-only cookies, and session-bound HMAC CSRF protection.
- Added explicit trusted-origin validation and credentialed local CORS.
- Added user ownership for projects, inherited task authorization, isolated
  aggregates, and authenticated workspace import with server-generated IDs.
- Added staged V3-to-V4 migrations, explicit designated-owner provisioning,
  backup/recovery runbooks, and fail-closed migration target verification.
- Added Next.js authentication restoration, protected navigation, logout,
  account-state isolation, in-memory CSRF handling, and explicit legacy import.
- Added focused and full backend/frontend verification for authentication,
  authorization, migration safety, stale-request isolation, and API transport.
- Kept the release local-development-only; email verification, recovery, MFA,
  OAuth, RBAC, teams, account deletion, distributed rate limiting, and
  PostgreSQL row-level security remain deferred.

## Version 3.0.0 - PostgreSQL persistence and workspace migration

- Added PostgreSQL 17 Docker Compose infrastructure with localhost-only
  binding, persistent storage, health checks, and separated bootstrap,
  migration, runtime, and test roles.
- Added SQLAlchemy 2.x typed models, Alembic migrations, schema constraints,
  indexes, cascade relationships, and transaction-safe workspace ordering.
- Added validated `/api/v1` project and task CRUD APIs, structured errors,
  derived progress and project names, pagination, and atomic workspace import.
- Added a dedicated PostgreSQL backend test database and automated API,
  integrity, transaction, security, and concurrency coverage.
- Connected the Next.js workspace to the API with typed Fetch contracts,
  bounded pagination loading, server-confirmed mutations, and failure states.
- Added explicit V2 LocalStorage migration with preview, conflict-safe import,
  verified database readback, fingerprinted completion markers, and backup
  preservation.
- Deferred large-payload optimization and scalability benchmarking; the
  unauthenticated application remains local-development-only pending Version 4.

## Step 8.1B hardening

- Added runtime validation and normalization for local workspace records,
  including allowed values, calendar dates, unique IDs, relationships, and
  derived progress.
- Added visible storage availability warnings and session-only fallback when
  localStorage cannot be read or written.
- Hardened the unavailable login form against native credential submission.
- Correctly classified Fetch response-body timeout, cancellation, malformed
  JSON, and superseded health requests.
- Improved dashboard ordering, modal focus containment, mobile navigation
  focus behavior, connectivity text, and homepage workspace navigation.
- Added native Node regression tests for repository mutations, persistence,
  validation, and API-client error handling.

## Step 8.2B–8.2C final hardening

- Fixed modal focus restoration so Escape, backdrop dismissal, close buttons,
  and form cancellation return focus to the original trigger after unmount,
  including under React Strict Mode.
- Aligned mobile project and task form button visuals with DOM and keyboard
  order by removing the reversing mobile action layout. Confirmation dialogs
  continue to use native `window.confirm` prompts.
- Final regression evidence: all 52 manual regression tests and six final
  automated verification checks passed.

## Version 2 — Frontend foundation and local workspace

- Added a Next.js TypeScript frontend with Tailwind CSS, App Router, `src/`,
  and the `@/*` alias.
- Added a responsive application shell with sidebar navigation, header, mobile
  navigation, and route highlighting.
- Added a login UI foundation with validation and password visibility controls;
  authentication remains intentionally unavailable.
- Added dashboard, project listing, and dynamic project detail views.
- Added local project/task creation, editing, deletion, status changes, and
  cascade deletion of project tasks.
- Added shared workspace types, mock data, repository operations, React state,
  localStorage persistence, reset-demo-data flow, and derived metrics.
- Added reusable forms, modals, buttons, inputs, status badges, loading states,
  empty states, and toast notifications.
- Added completed-task visual treatment and excluded completed tasks from
  dashboard upcoming tasks.
- Added a centralized typed Fetch API client and validated `GET /health`
  integration with Checking, Connected, Disconnected, and Retry states.
- Added explicit development CORS origins for the frontend health request.

## Version 1 — FastAPI foundation

- Added the FastAPI application and `GET /health` endpoint.
- Added a Python requirements file and local virtual-environment setup.
