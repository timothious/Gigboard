import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from app.core.config import get_config
from app.core.db import SessionLocal, engine
from app.core.errors import AppError
from app.core.migrations import alembic_config, migration_head, revisions
from app.core.security import verify_password
from app.modules.auth import service as auth_service
from app.modules.auth.models import AuditLog, User
from app.modules.files.models import Attachment
from app.modules.settings import service as settings_service
from app.modules.system import backups

log = logging.getLogger("app.system")
SCHEDULE_LOCK = 7_301_002  # pg advisory lock id: one scheduled backup at a time
DAILY = timedelta(hours=24)
RESTORE_PHRASE = "RESTORE"
WIPE_PHRASE = "DELETE ALL DATA"
# Business data. The owner account, settings, reference lists and the audit log survive a wipe.
WIPE_TABLES = (
    "activities, notes, attachments, taggings, tags, pending_records, email_events, sync_logs, "
    "time_entries, task_history, tasks, milestones, payments, expenses, invoice_items, invoices, projects, "
    "proposal_events, proposal_versions, proposals, leads, contacts, clients, exchange_rates"
)
_tasks: set[asyncio.Task[Any]] = set()


async def schema_revision(session: AsyncSession) -> str | None:
    return (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()


async def encrypt_default(session: AsyncSession) -> bool:
    owner = await auth_service.get_owner(session)
    return bool(owner and (await settings_service.get_all(session, owner)).get("backup_encrypt"))


async def create_backup(session: AsyncSession, trigger: str, encrypt: bool | None = None) -> str:
    revision = await schema_revision(session)
    if encrypt is None:
        encrypt = await encrypt_default(session)
    try:
        return await asyncio.to_thread(backups.create, trigger, revision, encrypt=encrypt)
    except backups.BackupError as exc:
        raise AppError(409, "backup_failed", str(exc)) from exc


def start_in_background(trigger: str, encrypt: bool) -> None:
    """Manual backups run after the request returns; the list shows them as running until done."""

    async def run() -> None:
        async with SessionLocal() as session:
            try:
                backup_id = await create_backup(session, trigger, encrypt)
                await asyncio.to_thread(backups.verify, backup_id)
                auth_service.audit(session, None, "backup", {"backup": backup_id, "trigger": trigger})
                await session.commit()
            except Exception:
                log.exception("backup failed")

    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def scheduled_backup() -> None:
    """NFR-REL-03: a daily backup when the newest manual or scheduled one is older than 24 hours, then
    retention. Called hourly by the scheduler."""
    async with SessionLocal() as session:
        locked = (await session.execute(select(func.pg_try_advisory_xact_lock(SCHEDULE_LOCK)))).scalar_one()
        if not locked:
            return
        recent = [
            r
            for r in backups.listing()
            if r["status"] == "ready" and r.get("trigger") in ("manual", "schedule")
        ]
        newest = backups.created_at(recent[0]["id"]) if recent else None
        if newest is None or datetime.now(UTC) - newest >= DAILY:
            backup_id = await create_backup(session, "schedule")
            problems = await asyncio.to_thread(backups.verify, backup_id)
            auth_service.audit(session, None, "backup", {"backup": backup_id, "trigger": "schedule"})
            if problems:
                log.error("scheduled backup %s failed verification: %s", backup_id, problems)
        removed = await asyncio.to_thread(backups.prune, datetime.now(UTC))
        if removed:
            log.info("retention removed %d backups", len(removed))
        await session.commit()


async def _missing_attachments() -> int:
    files_dir = get_config().files_dir
    async with SessionLocal() as session:
        paths = (await session.execute(select(Attachment.storage_path).distinct())).scalars().all()
    return sum(not (files_dir / p).is_file() for p in paths)


async def restore(request: Request, backup_id: str) -> dict[str, Any]:
    """FR-145: verify, take a snapshot of the current state, replace the database and files, migrate the
    restored schema up if it is older, and check every attachment is present (NFR-REL-07)."""
    try:
        problems = await asyncio.to_thread(backups.verify, backup_id)
        info = backups.manifest(backups.path_of(backup_id))
    except backups.BackupError as exc:
        raise AppError(404, "not_found", str(exc)) from exc
    if problems:
        raise AppError(409, "backup_invalid", "This backup failed verification: " + "; ".join(problems[:3]))
    if info.get("schema_revision") not in revisions():
        raise AppError(
            409, "backup_newer", "This backup was made by a newer version of Gigboard. Update first."
        )
    async with SessionLocal() as session:
        snapshot = await create_backup(session, "pre_restore")
        security_log = (await session.execute(select(AuditLog))).scalars().all()
        kept = [{c.name: getattr(row, c.key) for c in AuditLog.__table__.columns} for row in security_log]
    # Close every other connection so the restore can replace tables they may be using.
    async with engine.connect() as conn:
        await conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        )
    await engine.dispose()
    try:
        await asyncio.to_thread(backups.restore_database, backup_id)
    except backups.BackupError as exc:
        raise AppError(
            500, "restore_failed", f"{exc} Nothing was changed; snapshot {snapshot} is available."
        ) from exc
    await asyncio.to_thread(backups.restore_files, backup_id)
    if info["schema_revision"] != migration_head():
        await asyncio.to_thread(command.upgrade, alembic_config(), "head")
    missing = await _missing_attachments()
    async with SessionLocal() as session:
        # The security log is not rolled back: events after the backup (the wipe, say) stay on record.
        if kept:
            await session.execute(insert(AuditLog).values(kept).on_conflict_do_nothing(index_elements=["id"]))
        details = {"backup": backup_id, "snapshot": snapshot, "missing_attachments": str(missing)}
        auth_service.audit(session, request, "restore", details)
        await session.commit()
    return {"restored": backup_id, "snapshot": snapshot, "missing_attachments": missing}


async def wipe(session: AsyncSession, request: Request, user: User, password: str) -> str:
    """FR-149: deletes all business data after a safety backup. Needs the password and the typed phrase."""
    if not verify_password(user.password_hash, password):
        raise AppError(401, "unauthenticated", "The password is incorrect.")
    snapshot = await create_backup(session, "pre_wipe")
    await session.execute(text(f"TRUNCATE {WIPE_TABLES} CASCADE"))
    files_dir = get_config().files_dir
    for path in files_dir.rglob("*") if files_dir.exists() else []:
        if path.is_file():
            path.unlink()
    auth_service.audit(session, request, "wipe", {"snapshot": snapshot})
    await session.commit()
    return snapshot
