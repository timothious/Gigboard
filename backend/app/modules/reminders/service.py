import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import not_found, validation_error
from app.core.http import require_fields
from app.modules.activity import service as activity
from app.modules.reminders.models import Reminder
from app.modules.reminders.schemas import ReminderCreate, ReminderOut, ReminderPatch


def _instant(day: date, at: time | None, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, at or time.min, zone).astimezone(UTC)


def to_out(reminder: Reminder, tz: str, today: date) -> ReminderOut:
    local = reminder.remind_at.astimezone(ZoneInfo(tz))
    return ReminderOut(
        id=reminder.id, title=reminder.title, notes=reminder.notes, remind_on=local.date(),
        remind_time=None if reminder.all_day else local.time().replace(second=0, microsecond=0),
        all_day=reminder.all_day, done=reminder.done_at is not None, done_at=reminder.done_at,
        overdue=reminder.done_at is None and local.date() < today, created_at=reminder.created_at,
    )  # fmt: skip


async def get(session: AsyncSession, reminder_id: uuid.UUID) -> Reminder:
    reminder = await session.get(Reminder, reminder_id)
    if reminder is None:
        raise not_found("Reminder")
    return reminder


def _record(session: AsyncSession, reminder: Reminder, kind: str, summary: str, changes: Any = None) -> None:
    activity.record(
        session, entity_type="reminder", entity_id=reminder.id, activity_type=kind, summary=summary,
        changes=changes,
    )  # fmt: skip


async def create(session: AsyncSession, body: ReminderCreate, tz: str) -> Reminder:
    reminder = Reminder(
        title=body.title, notes=body.notes, all_day=body.remind_time is None,
        remind_at=_instant(body.remind_on, body.remind_time, ZoneInfo(tz)),
    )  # fmt: skip
    session.add(reminder)
    await session.flush()
    _record(session, reminder, "created", f"Reminder created: {reminder.title}")
    await session.commit()
    return reminder


async def update(session: AsyncSession, reminder: Reminder, body: ReminderPatch, tz: str) -> Reminder:
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "title", "remind_on", "all_day", "done")
    zone = ZoneInfo(tz)
    local = reminder.remind_at.astimezone(zone)
    day = changes.get("remind_on", local.date())
    all_day = changes.get(
        "all_day", reminder.all_day if "remind_time" not in changes else changes["remind_time"] is None
    )
    if all_day and changes.get("remind_time") is not None:
        raise validation_error("remind_time", "An all-day reminder has no time.")
    at = None if all_day else changes.get("remind_time", local.time())
    old = activity.snapshot(reminder, ("title", "notes", "remind_at", "all_day"))
    for key in ("title", "notes"):
        if key in changes:
            setattr(reminder, key, changes[key])
    if {"remind_on", "remind_time", "all_day"} & changes.keys():
        reminder.remind_at, reminder.all_day = _instant(day, at, zone), all_day
    if "done" in changes:
        reminder.done_at = clock.now() if changes["done"] else None
        if changes["done"] != (old.get("done_at") is not None):
            _record(
                session,
                reminder,
                "completed" if changes["done"] else "reopened",
                f"Reminder {'done' if changes['done'] else 'reopened'}: {reminder.title}",
            )
    diff = activity.diff(old, activity.snapshot(reminder, ("title", "notes", "remind_at", "all_day")))
    if diff:
        _record(session, reminder, "updated", f"Reminder updated: {reminder.title}", diff)
    await session.commit()
    return reminder


async def delete(session: AsyncSession, reminder: Reminder) -> None:
    _record(session, reminder, "deleted", f"Reminder deleted: {reminder.title}")
    await session.delete(reminder)
    await session.commit()


def list_stmt(*, start: date | None, end: date | None, include_done: bool, tz: str) -> Any:
    stmt = select(Reminder).order_by(Reminder.remind_at, Reminder.id)
    if not include_done:
        stmt = stmt.where(Reminder.done_at.is_(None))
    zone = ZoneInfo(tz)
    if start:
        stmt = stmt.where(Reminder.remind_at >= _instant(start, None, zone))
    if end:
        stmt = stmt.where(Reminder.remind_at < _instant(end + timedelta(days=1), None, zone))
    return stmt


async def calendar_items(session: AsyncSession, start: date, end: date, tz: str) -> list[dict[str, Any]]:
    zone = ZoneInfo(tz)
    rows = (await session.execute(list_stmt(start=start, end=end, include_done=False, tz=tz))).scalars()
    return [
        {"type": "reminder", "entity_type": "reminder", "id": r.id, "title": r.title,
         "date": r.remind_at.astimezone(zone).date(), "starts_at": None if r.all_day else r.remind_at,
         "status": "open"}
        for r in rows
    ]  # fmt: skip
