"""Running an integration: fetch, store each message once, classify it, queue it for review (FR-121..125).
A failure in one message never stops the others, and a failing provider never blocks the rest of the app."""

import asyncio
import logging
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, crypto
from app.core.db import SessionLocal
from app.core.errors import AppError, conflict, not_found
from app.modules.auth.models import User
from app.modules.integrations import inbox, matching
from app.modules.integrations.base import Adapter, AdapterError, NeedsReauth, RawMessage, UpstreamUnavailable
from app.modules.integrations.gmail import GmailAdapter
from app.modules.integrations.models import EmailEvent, Integration, PendingRecord, SyncLog
from app.modules.integrations.parsers import PARSER_NAME, ParseError, classify
from app.modules.settings import service as settings_service

log = logging.getLogger("app.integrations")
ADAPTERS: dict[str, Adapter] = {"gmail": GmailAdapter()}
PAUSE = timedelta(minutes=15)
LOG_RETENTION = timedelta(days=180)
PARK_AFTER_ERRORS = 3
_tasks: set[asyncio.Task[None]] = set()  # keeps background syncs alive until they finish


async def ensure_registry(session: AsyncSession) -> list[Integration]:
    """One row per registered adapter, created on first use (FR-137)."""
    rows = {i.provider: i for i in (await session.execute(select(Integration))).scalars()}
    for provider, adapter in ADAPTERS.items():
        if provider not in rows:
            rows[provider] = Integration(provider=provider, name=adapter.title)
            session.add(rows[provider])
    await session.commit()
    return sorted(rows.values(), key=lambda i: i.provider)


async def reset_stuck() -> None:
    """A crash can leave an integration marked running; on start-up it is idle again."""
    async with SessionLocal() as session:
        await session.execute(
            update(Integration).where(Integration.status == "running").values(status="idle")
        )
        await session.commit()


def secrets_of(integration: Integration) -> dict[str, Any] | None:
    return crypto.decrypt(integration.credentials_enc) if integration.credentials_enc else None


def _park(event: EmailEvent) -> None:
    event.error_count += 1
    event.processing_status = "failed" if event.error_count >= PARK_AFTER_ERRORS else "new"


async def _store_malformed(session: AsyncSession, integration: Integration, msg: RawMessage) -> None:
    """A message that cannot be parsed is kept as an unknown event with an error count (AC-INT-09)."""
    event = EmailEvent(
        integration_id=integration.id,
        provider_message_id=msg.provider_message_id,
        thread_id=msg.thread_id,
        received_at=msg.received_at,
        from_address=msg.from_address or "",
        subject=msg.subject,
        snippet=msg.snippet,
        event_type="unknown",
        parser_name=PARSER_NAME,
        error_count=0,
    )
    _park(event)
    session.add(event)
    await session.flush()


async def _ingest(
    session: AsyncSession, integration: Integration, msg: RawMessage, owner: dict[str, Any]
) -> str:
    """Returns 'created', 'skipped' (seen before) or 'failed'."""
    seen = await session.execute(
        select(EmailEvent.id).where(
            EmailEvent.integration_id == integration.id,
            EmailEvent.provider_message_id == msg.provider_message_id,
        )
    )
    if seen.first():
        return "skipped"
    try:
        async with session.begin_nested():
            parsed = classify(msg.from_address, msg.subject, f"{msg.snippet}\n{msg.body}")
            event = EmailEvent(
                integration_id=integration.id,
                provider_message_id=msg.provider_message_id,
                thread_id=msg.thread_id,
                received_at=msg.received_at,
                from_address=msg.from_address,
                subject=msg.subject,
                snippet=msg.snippet,
                body_text=msg.body if integration.config.get("store_body") else None,
                event_type=parsed.event_type,
                confidence=parsed.confidence,
                parser_name=PARSER_NAME,
                extracted=parsed.extracted,
                processing_status="parsed",
            )
            session.add(event)
            await session.flush()
            record = await inbox.create_pending(session, integration, event, parsed)
            if record is not None:
                event.processing_status = "pending_review"
    except IntegrityError:
        return "skipped"  # the same job was already queued by an earlier email
    except ParseError:
        await _store_malformed(session, integration, msg)
        return "failed"
    await session.commit()  # each message stands alone, so a later failure cannot undo it
    if record is not None and _auto_accepts(integration, event, record):
        try:
            await inbox.accept(
                session,
                record,
                overrides={},
                link_to_id=None,
                ttl_days=int(owner["proposal_ttl_days"]),
                base_currency=str(owner["base_currency"]),
            )
        except AppError:
            await session.rollback()  # stays in the inbox for the owner to handle
    return "created"


def _auto_accepts(integration: Integration, event: EmailEvent, record: Any) -> bool:
    enabled = integration.auto_accept.get(event.event_type) is True
    sure = event.confidence >= matching.THRESHOLD
    return enabled and sure and (record.target_type == "lead" or record.matched_entity_id is not None)


async def reprocess(session: AsyncSession, event_id: uuid.UUID) -> EmailEvent:
    """Classifies a stored event again, for example after the parser rules were improved (diagnostics)."""
    event = await session.get(EmailEvent, event_id)
    if event is None:
        raise not_found("Email event")
    if event.processing_status in ("accepted", "rejected", "ignored"):
        raise conflict("invalid_state", f"This event was already {event.processing_status}.")
    integration = await session.get(Integration, event.integration_id)
    assert integration is not None
    try:
        parsed = classify(
            event.from_address, event.subject, f"{event.snippet or ''}\n{event.body_text or ''}"
        )
    except ParseError:
        _park(event)
        await session.commit()
        return event
    event.event_type, event.extracted = parsed.event_type, parsed.extracted
    event.confidence = Decimal(str(parsed.confidence))
    open_record = await session.execute(
        select(PendingRecord.id).where(
            PendingRecord.email_event_id == event.id, PendingRecord.status == "pending"
        )
    )
    if open_record.first() is None:
        try:
            async with session.begin_nested():
                record = await inbox.create_pending(session, integration, event, parsed)
        except IntegrityError:
            record = None
        event.processing_status = "pending_review" if record else "parsed"
    await session.commit()
    return event


async def start(session: AsyncSession, integration_id: uuid.UUID, trigger: str) -> SyncLog:
    """Marks the integration running and opens a log row. Raises 409 when it cannot run now."""
    integration = (
        await session.execute(select(Integration).where(Integration.id == integration_id).with_for_update())
    ).scalar_one()
    if integration.status == "disconnected" or integration.credentials_enc is None:
        raise conflict("not_connected", "Connect the integration first.")
    if integration.status == "running":
        raise conflict("already_running", "A sync is already running.")
    if integration.paused_until and integration.paused_until > clock.now():
        raise conflict(
            "paused", f"Paused after repeated failures until {integration.paused_until:%H:%M} UTC."
        )
    integration.status, integration.last_sync_at = "running", clock.now()
    entry = SyncLog(integration_id=integration.id, trigger=trigger, started_at=clock.now())
    session.add(entry)
    await session.commit()
    return entry


async def execute(log_id: uuid.UUID) -> None:
    """The body of a sync, run in its own session so the request that started it can finish."""
    async with SessionLocal() as session:
        entry = await session.get(SyncLog, log_id)
        assert entry is not None
        integration = await session.get(Integration, entry.integration_id)
        assert integration is not None
        counts = {"created": 0, "skipped": 0, "failed": 0}
        fetched = 0
        error: str | None = None
        try:
            secrets = secrets_of(integration)
            if secrets is None:
                raise NeedsReauth("The saved access cannot be read. Connect the integration again.")
            result, secrets = await ADAPTERS[integration.provider].fetch(
                integration.config, secrets, integration.cursor
            )
            integration.credentials_enc = crypto.encrypt(secrets)
            owner = await _owner_settings(session)
            fetched = len(result.messages)
            for msg in result.messages:
                counts[await _ingest(session, integration, msg, owner)] += 1
            integration.cursor = result.cursor or integration.cursor
            integration.status, integration.last_success_at = "idle", clock.now()
            integration.consecutive_failures, integration.paused_until, integration.last_error = 0, None, None
        except NeedsReauth as exc:
            integration.status, error = "needs_reauth", str(exc)
        except UpstreamUnavailable as exc:
            integration.status, integration.paused_until, error = "failed", clock.now() + PAUSE, str(exc)
        except AdapterError as exc:
            integration.status, error = "failed", str(exc)
        except Exception:
            log.exception("sync failed for integration %s", integration.id)
            integration.status, error = "failed", "Unexpected error. See the server log."
        if error:
            integration.last_error = error
            integration.consecutive_failures += 1
        entry.finished_at = clock.now()
        entry.items_fetched, entry.items_created = fetched, counts["created"]
        entry.items_skipped, entry.items_failed, entry.error_message = (
            counts["skipped"],
            counts["failed"],
            error,
        )
        entry.status = "failed" if error else ("partial" if counts["failed"] else "success")
        if counts["failed"] and not error:
            entry.error_message = f"{counts['failed']} messages could not be parsed."
        await session.commit()


async def _owner_settings(session: AsyncSession) -> dict[str, Any]:
    user = (await session.execute(select(User))).scalars().first()
    assert user is not None
    return await settings_service.get_all(session, user)


def run_in_background(log_id: uuid.UUID) -> None:
    task = asyncio.create_task(execute(log_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def sync_now(integration_id: uuid.UUID, trigger: str) -> SyncLog:
    async with SessionLocal() as session:
        return await start(session, integration_id, trigger)


async def poll_due() -> None:
    """The scheduled tick: every connected, enabled integration whose interval has passed."""
    async with SessionLocal() as session:
        now = clock.now()
        rows = (
            await session.execute(
                select(Integration).where(
                    Integration.is_enabled.is_(True),
                    Integration.status.in_(("idle", "failed")),
                    Integration.credentials_enc.is_not(None),
                )
            )
        ).scalars()
        due = [
            i.id
            for i in rows
            if (i.paused_until is None or i.paused_until <= now)
            and (i.last_sync_at is None or i.last_sync_at + timedelta(minutes=i.sync_interval_minutes) <= now)
        ]
        await session.execute(delete(SyncLog).where(SyncLog.started_at < now - LOG_RETENTION))
        await session.commit()
    for integration_id in due:
        try:
            entry = await sync_now(integration_id, "schedule")
        except AppError:
            continue
        await execute(entry.id)
