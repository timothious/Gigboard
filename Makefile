# Everyday commands. Run `make help` for the list.
COMPOSE := docker compose -f docker-compose.yml -f docker-compose.dev.yml
TEST_DB_URL := postgresql+asyncpg://postgres:test@127.0.0.1:15999/gigboard_test
TEST_ENV := DATABASE_URL=$(TEST_DB_URL) SECRET_KEY=test-secret-key-test-secret-key-0123

.PHONY: help up down logs ps backup test-db test lint build check

help:  ## list the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

up:  ## build and start the app (web on 127.0.0.1:18480)
	$(COMPOSE) up -d --build

down:  ## stop the app (data volumes are kept)
	$(COMPOSE) down

logs:  ## follow the backend log
	$(COMPOSE) logs -f backend

ps:  ## show container status
	$(COMPOSE) ps

backup:  ## take and verify a backup now
	$(COMPOSE) exec backend python -m app.cli backup

test-db:  ## start a throwaway PostgreSQL 16 for the backend tests (port 15999)
	docker start gigboard-test-db 2>/dev/null || docker run -d --name gigboard-test-db \
		-e POSTGRES_PASSWORD=test -e POSTGRES_DB=gigboard_test -p 127.0.0.1:15999:5432 postgres:16-alpine

test: test-db  ## backend tests (backup tests need pg_dump 16+ on the host, otherwise they are skipped)
	cd backend && $(TEST_ENV) .venv/bin/python -m pytest -q -p no:logging

lint:  ## ruff, mypy, eslint and TypeScript
	cd backend && .venv/bin/ruff check app tests && $(TEST_ENV) .venv/bin/mypy app
	cd frontend && npm run lint && npx tsc -b

build:  ## production build of the frontend
	cd frontend && npm run build

check: lint test build  ## everything CI runs
