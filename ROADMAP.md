# Roadmap

## V1 - FastAPI foundation

- FastAPI application scaffold
- `GET /health` endpoint
- Local Python development setup

## V2 - Functional frontend and local demo workspace

- Next.js TypeScript frontend with App Router and Tailwind CSS
- Reusable application shell and responsive navigation
- Login UI foundation without authentication
- Dashboard and project/task pages
- Local project/task CRUD with shared React state
- Browser LocalStorage demo persistence
- Typed frontend API client and FastAPI health indicator

## V3 - Database, business APIs, and migration - complete

- PostgreSQL through Docker Compose with separated database roles
- SQLAlchemy 2.x models and Alembic migrations
- Project/task REST APIs with validation, transactions, ordering, and errors
- Dedicated PostgreSQL backend tests and frontend API tests
- PostgreSQL-backed Next.js workspace persistence
- Explicit, atomic V2 LocalStorage migration with verified readback
- Deferred: large-payload optimization, import benchmarking, and scalable
  aggregate workspace loading

## V4 - Secure authentication and authorization - complete

- Argon2id email/password authentication with development-only registration
- PostgreSQL-backed opaque-token sessions, revocation, expiry, and cleanup
- Session-bound HMAC CSRF protection and explicit trusted-origin CORS
- Protected routes and ownership-aware project/task access
- User-specific data isolation and authenticated workspace import
- Explicit V3 designated-owner migration with backup and target safeguards
- Authenticated frontend API integration and account-state isolation
- Backend and frontend authentication, authorization, and migration tests

## V5 - Production readiness - future

- Comprehensive production hardening
- Browser end-to-end testing expansion
- Security review and deployment hardening
- CI/CD and hosting documentation
