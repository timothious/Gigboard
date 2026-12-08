"""Backups, restore, export, wipe, audit log and rate limits (FR-143..149, AC-SET-02..06, AC-SET-10)."""

import io
import json
import shutil
import subprocess
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

from app.core import ratelimit
from app.core.config import get_config
from app.core.db import SessionLocal, engine
from app.modules.system import backups, service
from tests.conftest import BASE, PASSWORD, make_client, make_project


def _pg_major(tool: str) -> int:
    try:
        out = subprocess.run([tool, "--version"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return 0
    return int(out.split()[-1].split(".")[0])


# pg_dump must be at least as new as the server (16); older clients cannot dump it.
needs_pg_tools = pytest.mark.skipif(_pg_major("pg_dump") < 16, reason="needs pg_dump/pg_restore 16 or newer")


@pytest.fixture(autouse=True)
def empty_backup_dir() -> None:
    root = get_config().backup_dir
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)


async def take_backup(trigger: str, *, encrypt: bool) -> str:
    async with SessionLocal() as session:
        return await service.create_backup(session, trigger, encrypt)


def test_retention_keeps_fourteen_days_then_eight_weeks() -> None:
    now = datetime(2026, 12, 31, 12, tzinfo=UTC)
    daily = [f"gigboard-{now - timedelta(days=d):%Y%m%dT%H%M%SZ}" for d in range(0, 120)]
    gone = set(backups.expired(daily, now))
    kept = [b for b in daily if b not in gone]
    assert len(kept) == 15 + 8  # days 0..14 inclusive, then one per week for eight weeks
    weeks = {
        backups.created_at(b).isocalendar()[:2]
        for b in kept
        if now - backups.created_at(b) > timedelta(days=14)
    }
    assert len(weeks) == 8
    assert backups.expired(daily[-1:], now) == []  # the newest backup always stays, however old


def test_backup_ids_cannot_escape_the_folder() -> None:
    for bad in ("../etc", "gigboard-2026", "gigboard-20261208T120000Z/../x", "/tmp"):
        with pytest.raises(backups.BackupError):
            backups.path_of(bad)


def test_uploaded_archives_with_unexpected_names_are_refused() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        manifest = {"created_at": "2026-12-08T10:00:00+00:00", "sha256": {"../evil": "x"}, "attachments": []}
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("../evil", "boom")
    with pytest.raises(backups.BackupError):
        backups.import_zip(io.BytesIO(buffer.getvalue()))


def test_rate_limits() -> None:
    assert all(ratelimit.allow("1.2.3.4", "POST", "/api/v1/system/wipe") for _ in range(10))
    assert not ratelimit.allow("1.2.3.4", "POST", "/api/v1/system/wipe")  # heavy: 10 a minute
    assert ratelimit.allow("1.2.3.4", "GET", "/api/v1/leads")  # the general budget is separate
    assert all(ratelimit.allow("5.6.7.8", "GET", "/api/v1/leads") for _ in range(300))
    assert not ratelimit.allow("5.6.7.8", "GET", "/api/v1/leads")


async def test_heavy_endpoints_answer_429(api: httpx.AsyncClient) -> None:
    for _ in range(10):
        r = await api.post(f"{BASE}/system/wipe", json={"confirm_phrase": "no", "password": PASSWORD})
        assert r.status_code == 422
    limited = await api.post(f"{BASE}/system/wipe", json={"confirm_phrase": "no", "password": PASSWORD})
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
    assert limited.json()["error"]["code"] == "rate_limited"


async def test_export_zip_and_csv_leave_secrets_out(api: httpx.AsyncClient) -> None:
    client = await make_client(api, "Acme")
    project = await make_project(api, client)
    pdf = b"%PDF-1.4 exported"
    await api.post(f"{BASE}/projects/{project['id']}/attachments", files={"file": ("spec.pdf", pdf)})
    r = await api.get(f"{BASE}/export/full")
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('gigboard-export.zip"')
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    manifest = json.loads(archive.read("manifest.json"))
    assert manifest["rows"]["clients"] == 1 and manifest["rows"]["projects"] == 1
    users = json.loads(archive.read("data/users.json"))
    assert "password_hash" not in users[0] and "totp_secret_enc" not in users[0]
    assert "data/auth_sessions.json" not in archive.namelist()
    assert [n for n in archive.namelist() if n.startswith("files/")] and pdf in [
        archive.read(n) for n in archive.namelist() if n.startswith("files/")
    ]
    csv = await api.get(f"{BASE}/export/clients.csv")
    assert "name" in csv.text.splitlines()[0].split(",")
    assert "Acme" in csv.text
    assert (await api.get(f"{BASE}/export/users.csv")).status_code == 404
    events = [e["event"] for e in (await api.get(f"{BASE}/audit-log")).json()["items"]]
    assert events.count("export") == 2


async def test_wipe_needs_phrase_and_password(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    taken: list[str] = []

    async def fake_backup(session: object, trigger: str, encrypt: bool | None = None) -> str:
        taken.append(trigger)
        return "gigboard-20261208T120000Z"

    monkeypatch.setattr(service, "create_backup", fake_backup)
    await make_project(api, await make_client(api))
    assert (
        await api.post(f"{BASE}/system/wipe", json={"confirm_phrase": "delete", "password": PASSWORD})
    ).status_code == 422
    wrong = await api.post(
        f"{BASE}/system/wipe", json={"confirm_phrase": "DELETE ALL DATA", "password": "nope"}
    )
    assert wrong.status_code == 401 and taken == []
    ok = await api.post(
        f"{BASE}/system/wipe", json={"confirm_phrase": "DELETE ALL DATA", "password": PASSWORD}
    )
    assert ok.status_code == 200 and ok.json()["snapshot"] and taken == ["pre_wipe"]
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 0
    assert (await api.get(f"{BASE}/auth/me")).status_code == 200  # the owner and settings survive
    assert (await api.get(f"{BASE}/platforms")).json()  # so do the reference lists
    assert "wipe" in [e["event"] for e in (await api.get(f"{BASE}/audit-log")).json()["items"]]


@needs_pg_tools
async def test_backup_verify_detects_tampering(api: httpx.AsyncClient) -> None:
    await make_client(api, "Before backup")
    backup_id = await take_backup("manual", encrypt=False)
    assert backups.verify(backup_id) == []
    listed = (await api.get(f"{BASE}/backups")).json()
    assert listed[0]["id"] == backup_id and listed[0]["verification"]["ok"] is True
    dump = backups.path_of(backup_id) / "db.dump"
    data = bytearray(dump.read_bytes())
    data[len(data) // 2] ^= 0xFF
    dump.write_bytes(bytes(data))
    verified = (await api.post(f"{BASE}/backups/{backup_id}/verify")).json()
    assert verified["verification"]["ok"] is False  # AC-SET-03


@needs_pg_tools
async def test_encrypted_backup_download_upload_round_trip(api: httpx.AsyncClient) -> None:
    backup_id = await take_backup("manual", encrypt=True)
    folder = backups.path_of(backup_id)
    assert {p.name for p in folder.iterdir()} >= {"db.dump.enc", "files.tar.gz.enc", "manifest.json"}
    assert backups.verify(backup_id) == []
    zipped = (await api.get(f"{BASE}/backups/{backup_id}/download")).content
    shutil.rmtree(folder)
    up = await api.post(f"{BASE}/backups/upload", files={"file": ("b.zip", zipped)})
    assert up.status_code == 201 and up.json()["id"] == backup_id and up.json()["verification"]["ok"]
    again = await api.post(f"{BASE}/backups/upload", files={"file": ("b.zip", zipped)})
    assert again.status_code == 422  # already here
    junk = await api.post(f"{BASE}/backups/upload", files={"file": ("b.zip", b"not a zip")})
    assert junk.status_code == 422


@needs_pg_tools
async def test_restore_drill(api: httpx.AsyncClient) -> None:
    """AC-SET-04/05: seed, back up, wipe, restore; rows, files and totals match, and a snapshot exists."""
    client = await make_client(api, "Acme")
    project = await make_project(api, client)
    await api.post(
        f"{BASE}/payments",
        json={
            "project_id": project["id"],
            "amount": {"amount": "750.00", "currency": "USD"},
            "received_date": "2026-12-01",
        },
    )
    pdf = b"%PDF-1.4 restore me"
    await api.post(f"{BASE}/projects/{project['id']}/attachments", files={"file": ("spec.pdf", pdf)})
    backup_id = await take_backup("manual", encrypt=False)

    ok = await api.post(
        f"{BASE}/system/wipe", json={"confirm_phrase": "DELETE ALL DATA", "password": PASSWORD}
    )
    assert ok.status_code == 200
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 0

    wrong = await api.post(f"{BASE}/backups/{backup_id}/restore", json={"confirm_phrase": "restore"})
    assert wrong.status_code == 422
    r = await api.post(f"{BASE}/backups/{backup_id}/restore", json={"confirm_phrase": "RESTORE"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["restored"] == backup_id and body["missing_attachments"] == 0
    triggers = {b["id"]: b["trigger"] for b in (await api.get(f"{BASE}/backups")).json()}
    assert triggers[body["snapshot"]] == "pre_restore"
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 1
    revenue = (
        await api.get(f"{BASE}/revenue/summary", params={"from": "2026-01-01", "to": "2026-12-31"})
    ).json()
    assert revenue["total"] == "750.00"
    files = (await api.get(f"{BASE}/projects/{project['id']}/attachments")).json()
    assert (await api.get(f"{BASE}/attachments/{files[0]['id']}/download")).content == pdf
    async with engine.connect() as conn:
        events = (
            (await conn.execute(text("SELECT event FROM audit_log ORDER BY occurred_at"))).scalars().all()
        )
    assert events[-1] == "restore" and "wipe" in events  # the security log survives the restore


@needs_pg_tools
async def test_scheduled_backup_runs_once_a_day(api: httpx.AsyncClient) -> None:
    await service.scheduled_backup()
    first = (await api.get(f"{BASE}/backups")).json()
    assert len(first) == 1 and first[0]["trigger"] == "schedule" and first[0]["verification"]["ok"]
    await service.scheduled_backup()
    assert len((await api.get(f"{BASE}/backups")).json()) == 1  # not again within 24 hours
