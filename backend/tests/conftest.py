import os
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

DATABASE_URL = os.environ.get("DATABASE_URL", "")
# Tests truncate tables, so refuse to run against anything that is not a *_test database.
if not DATABASE_URL.rsplit("/", 1)[-1].endswith("_test"):
    pytest.exit("Set DATABASE_URL to a database whose name ends in _test.", returncode=2)
os.environ.setdefault("SECRET_KEY", "test-secret-key-test-secret-key-0123")
os.environ["FILES_DIR"] = tempfile.mkdtemp(prefix="gigboard-test-files-")
os.environ["BACKUP_DIR"] = tempfile.mkdtemp(prefix="gigboard-test-backups-")

import httpx  # noqa: E402
from sqlalchemy import bindparam, text  # noqa: E402

from app.core import ratelimit  # noqa: E402
from app.core.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth import service as auth_service  # noqa: E402

PASSWORD = "correct horse battery staple"
EMAIL = "owner@example.com"
BASE = "/api/v1"
SEEDED_SERVICE_CATEGORIES = [
    "Web development",
    "Mobile development",
    "Design",
    "Writing",
    "Data/AI",
    "DevOps",
    "Consulting",
]
SEEDED_EXPENSE_CATEGORIES = [
    "Software",
    "Hardware",
    "Platform fees",
    "Taxes",
    "Marketing",
    "Education",
    "Office",
    "Other",
]
RESET_TABLES = (
    "activities, notes, attachments, pending_records, email_events, sync_logs, integrations, "
    "taggings, tags, time_entries, task_history, task_checklist_items, tasks, milestones, reminders, "
    "payments, expenses, invoice_items, invoices, projects, "
    "proposal_events, proposal_versions, proposals, leads, contacts, clients, settings, auth_sessions, "
    "audit_log, users, exchange_rates"
)


@pytest.fixture(scope="session", autouse=True)
def migrated() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parent.parent,
        check=True,
    )


@pytest.fixture(autouse=True)
async def clean_database() -> AsyncIterator[None]:
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {RESET_TABLES} CASCADE"))
        await conn.execute(text("DELETE FROM platforms WHERE NOT is_system"))
        await conn.execute(
            text("DELETE FROM service_categories WHERE name NOT IN :names").bindparams(
                bindparam("names", value=SEEDED_SERVICE_CATEGORIES, expanding=True)
            )
        )
        await conn.execute(
            text("DELETE FROM expense_categories WHERE name NOT IN :names").bindparams(
                bindparam("names", value=SEEDED_EXPENSE_CATEGORIES, expanding=True)
            )
        )
        await conn.execute(text("UPDATE platforms SET is_active = true"))
        await conn.execute(text("UPDATE currencies SET is_enabled = true"))
    auth_service.reset_throttle()
    ratelimit.reset()
    yield


@pytest.fixture
async def anon() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def api(anon: httpx.AsyncClient) -> httpx.AsyncClient:
    """A client signed in as the owner, with the CSRF header preset."""
    r = await anon.post(f"{BASE}/setup", json={"email": EMAIL, "display_name": "Owner", "password": PASSWORD})
    assert r.status_code == 201, r.text
    anon.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return anon


@pytest.fixture
async def platform_id(api: httpx.AsyncClient) -> str:
    return await platform(api, "upwork")


async def platform(api: httpx.AsyncClient, code: str) -> str:
    rows = (await api.get(f"{BASE}/platforms")).json()
    return next(p["id"] for p in rows if p["code"] == code)


async def make_client(api: httpx.AsyncClient, name: str = "Acme") -> str:
    r = await api.post(f"{BASE}/clients", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def make_project(api: httpx.AsyncClient, client_id: str | None = None, **extra: object) -> dict:
    body = {"client_id": client_id or await make_client(api), "name": "Dashboard build", **extra}
    r = await api.post(f"{BASE}/projects", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def make_task(api: httpx.AsyncClient, **extra: object) -> dict:
    r = await api.post(f"{BASE}/tasks", json={"title": "Build auth screens", **extra})
    assert r.status_code == 201, r.text
    return r.json()


async def set_status(api: httpx.AsyncClient, task_id: str, to: str, **extra: object) -> httpx.Response:
    return await api.post(f"{BASE}/tasks/{task_id}/status", json={"to_status": to, **extra})
