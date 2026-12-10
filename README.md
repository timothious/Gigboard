# Gigboard

A private, single-user workspace for running a freelance business: leads, clients, proposals, projects,
tasks (with subtasks, checklists and repeating tasks), time reports, a calendar with reminders and drag-to-reschedule,
invoices, payments, expenses, analytics and reports in any currency you have a rate for, with optional Gmail import of
Upwork and Fiverr notifications. It runs on your own machine with Docker; nothing leaves it unless you connect Gmail.

## Run it

Requirements: Docker with Compose v2.

```bash
cp .env.example .env        # then set POSTGRES_PASSWORD and SECRET_KEY (see the comments in the file)
make up                     # or: docker compose up -d --build
```

Open http://localhost:18480 and create your account (the first visit runs the setup; there is only ever one
account). Ports bind to 127.0.0.1 only. `make help` lists the everyday commands.

**Keep a copy of `.env`, especially `SECRET_KEY`.** It signs logins and encrypts saved Gmail access, the
two-step sign-in secret and encrypted backups. Without it those cannot be read.

## What is where

```
backend/    FastAPI, SQLAlchemy 2 (async), PostgreSQL 16, Alembic migrations, pytest
frontend/   React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query (see frontend/README.md)
docker-compose.yml       database, backend and the web server (nginx serving the app and proxying /api)
docker-compose.dev.yml   also publishes the API on 127.0.0.1:18400 and the database on 127.0.0.1:15432
RUNBOOK.md               backups, restore, upgrades, Gmail setup and troubleshooting
```

## Develop

```bash
make test-db                        # a throwaway PostgreSQL 16 on 127.0.0.1:15999
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
make check                          # ruff, mypy, eslint, TypeScript, backend tests, frontend build
```

The backup and restore tests need `pg_dump`/`pg_restore` 16 or newer on the host; older clients make them
skip. CI (`.github/workflows/ci.yml`) runs everything on each push and pull request.

Frontend development with hot reload: start the stack with the dev override, then `cd frontend && npm run dev`.
