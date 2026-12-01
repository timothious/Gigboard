import csv
import io
import uuid
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import conflict, not_found, validation_error
from app.modules.activity import service as activity
from app.modules.clients.models import Client
from app.modules.projects.models import Project
from app.modules.reference.models import ServiceCategory
from app.modules.tasks.models import Task
from app.modules.time.models import TimeEntry
from app.modules.time.schemas import EntryCreate, EntryPatch, TimerStart

MAX_FUTURE = timedelta(hours=24)  # BR-18


def _duration(started: datetime, ended: datetime) -> int:
    return max(0, int((ended - started).total_seconds()))


def _scope(entry: TimeEntry) -> dict[str, Any]:
    return {"project_id": entry.project_id}


async def current(session: AsyncSession) -> TimeEntry | None:
    stmt = select(TimeEntry).where(TimeEntry.ended_at.is_(None))
    return (await session.execute(stmt)).scalar_one_or_none()


async def get(session: AsyncSession, entry_id: uuid.UUID) -> TimeEntry:
    entry = await session.get(TimeEntry, entry_id)
    if entry is None:
        raise not_found("Time entry")
    return entry


async def _resolve(
    session: AsyncSession, task_id: uuid.UUID | None, project_id: uuid.UUID | None
) -> tuple[uuid.UUID | None, uuid.UUID]:
    """Time always belongs to a project; a task, if given, must belong to that same project."""
    if task_id is not None:
        task = await session.get(Task, task_id)
        if task is None or task.deleted_at is not None:
            raise validation_error("task_id", "Referenced record does not exist.")
        if task.project_id is None:
            raise validation_error(
                "task_id", "Personal tasks have no project, so time cannot be tracked on them."
            )
        if project_id not in (None, task.project_id):
            raise validation_error("project_id", "The task belongs to a different project.")
        return task_id, task.project_id
    if project_id is None:
        raise validation_error("project_id", "Provide a task or a project.")
    await ensure_exists(session, Project, project_id, "project_id")
    return None, project_id


def _stop(entry: TimeEntry, now: datetime) -> None:
    entry.ended_at = now
    entry.duration_seconds = _duration(entry.started_at, now)


async def start(session: AsyncSession, body: TimerStart) -> TimeEntry:
    task_id, project_id = await _resolve(session, body.task_id, body.project_id)
    running = (
        await session.execute(select(TimeEntry).where(TimeEntry.ended_at.is_(None)).with_for_update())
    ).scalar_one_or_none()
    now = clock.now()
    if running is not None:
        if not body.stop_current:
            raise conflict(
                "timer_running", "A timer is already running.", [{"running_entry_id": str(running.id)}]
            )
        _stop(running, now)
    entry = TimeEntry(task_id=task_id, project_id=project_id, started_at=now, note=body.note)
    session.add(entry)
    try:
        await session.commit()
    except IntegrityError as exc:  # lost a race: the unique index allows one running timer
        await session.rollback()
        raise conflict("timer_running", "A timer is already running.") from exc
    return entry


async def stop(session: AsyncSession) -> TimeEntry:
    entry = (
        await session.execute(select(TimeEntry).where(TimeEntry.ended_at.is_(None)).with_for_update())
    ).scalar_one_or_none()
    if entry is None:
        raise not_found("Running timer")
    _stop(entry, clock.now())
    await session.commit()
    return entry


async def overlaps(
    session: AsyncSession, started: datetime, ended: datetime, exclude: uuid.UUID | None
) -> list[str]:
    """FR-085: overlapping entries are allowed but reported."""
    stmt = select(TimeEntry).where(
        TimeEntry.started_at < ended, func.coalesce(TimeEntry.ended_at, clock.now()) > started
    )
    if exclude:
        stmt = stmt.where(TimeEntry.id != exclude)
    return [
        f"Overlaps an entry from {e.started_at.isoformat()} to "
        f"{e.ended_at.isoformat() if e.ended_at else 'now'}."
        for e in (await session.execute(stmt)).scalars()
    ]


def _check_not_future(field: str, value: datetime) -> None:
    if value > clock.now() + MAX_FUTURE:
        raise validation_error(field, "Entries cannot be more than 24 hours in the future.")


async def create(session: AsyncSession, body: EntryCreate) -> tuple[TimeEntry, list[str]]:
    task_id, project_id = await _resolve(session, body.task_id, body.project_id)
    ended = body.ended_at or body.started_at + timedelta(seconds=body.duration_seconds or 0)
    _check_not_future("started_at", body.started_at)
    _check_not_future("ended_at", ended)
    entry = TimeEntry(
        task_id=task_id, project_id=project_id, started_at=body.started_at, ended_at=ended,
        duration_seconds=_duration(body.started_at, ended), billable=body.billable, note=body.note,
    )  # fmt: skip
    session.add(entry)
    await session.flush()
    warnings = await overlaps(session, entry.started_at, ended, entry.id)
    activity.record(
        session, entity_type="time_entry", entity_id=entry.id, activity_type="created",
        summary=f"Time logged: {_hours(entry.duration_seconds)}", **_scope(entry),
    )  # fmt: skip
    await session.commit()
    return entry, warnings


def _hours(seconds: int | None) -> str:
    minutes = round((seconds or 0) / 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


async def update(session: AsyncSession, entry: TimeEntry, body: EntryPatch) -> tuple[TimeEntry, list[str]]:
    changes = body.model_dump(exclude_unset=True)
    for key in ("started_at", "billable"):
        if key in changes and changes[key] is None:
            raise validation_error(key, "Cannot be null.")
    if entry.is_running and changes.get("ended_at") is not None:
        raise validation_error("ended_at", "Stop the timer instead of setting an end time.")
    old = activity.snapshot(entry, changes.keys())
    for key, value in changes.items():
        setattr(entry, key, value)
    if entry.ended_at is not None:
        if entry.ended_at < entry.started_at:
            raise validation_error("ended_at", "Must not be before started_at.")
        _check_not_future("ended_at", entry.ended_at)
        entry.duration_seconds = _duration(entry.started_at, entry.ended_at)
    _check_not_future("started_at", entry.started_at)
    diff = activity.diff(old, activity.snapshot(entry, changes.keys()))
    warnings: list[str] = []
    if diff:
        activity.record(
            session, entity_type="time_entry", entity_id=entry.id, activity_type="updated",
            summary="Time entry edited", changes=diff, **_scope(entry),
        )  # fmt: skip
        if entry.ended_at is not None:
            warnings = await overlaps(session, entry.started_at, entry.ended_at, entry.id)
    await session.commit()
    return entry, warnings


async def delete(session: AsyncSession, entry: TimeEntry) -> None:
    activity.record(
        session, entity_type="time_entry", entity_id=entry.id, activity_type="deleted",
        summary=f"Time entry deleted: {_hours(entry.duration_seconds)}", **_scope(entry),
    )  # fmt: skip
    await session.delete(entry)
    await session.commit()


def list_stmt(
    *, task_id: uuid.UUID | None, project_id: uuid.UUID | None, started_gte: datetime | None,
    started_lte: datetime | None, billable: bool | None,
) -> Any:  # fmt: skip
    stmt = select(TimeEntry)
    if task_id:
        stmt = stmt.where(TimeEntry.task_id == task_id)
    if project_id:
        stmt = stmt.where(TimeEntry.project_id == project_id)
    if started_gte:
        stmt = stmt.where(TimeEntry.started_at >= started_gte)
    if started_lte:
        stmt = stmt.where(TimeEntry.started_at <= started_lte)
    if billable is not None:
        stmt = stmt.where(TimeEntry.billable == billable)
    return stmt


async def seconds_by_project(session: AsyncSession, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    stmt = (
        select(TimeEntry.project_id, func.coalesce(func.sum(TimeEntry.duration_seconds), 0))
        .where(TimeEntry.project_id.in_(project_ids))
        .group_by(TimeEntry.project_id)
    )
    found = {r[0]: int(r[1] or 0) for r in (await session.execute(stmt)).all()}
    return {i: found.get(i, 0) for i in project_ids}


# --- reports --------------------------------------------------------------------------------


def _day_segments(start: datetime, end: datetime, zone: ZoneInfo) -> Iterator[tuple[date, int]]:
    """Splits [start, end) at local midnights so an entry spanning midnight counts on both days."""
    cursor = start
    while cursor < end:
        local_day = cursor.astimezone(zone).date()
        midnight = datetime.combine(local_day + timedelta(days=1), time.min, zone)
        segment_end = min(end, midnight)
        yield local_day, int((segment_end - cursor).total_seconds())
        cursor = segment_end


async def report(
    session: AsyncSession, *, group_by: str, start: date, end: date, tz: str, week_start: str
) -> list[dict[str, Any]]:
    zone = ZoneInfo(tz)
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    stmt = select(TimeEntry, Project, Client.name, ServiceCategory.name).where(
        TimeEntry.ended_at.is_not(None), TimeEntry.started_at < hi, TimeEntry.ended_at > lo
    )
    stmt = (
        stmt.join(Project, Project.id == TimeEntry.project_id)
        .join(Client, Client.id == Project.client_id)
        .outerjoin(ServiceCategory, ServiceCategory.id == Project.service_category_id)
    )
    totals: dict[str, dict[str, Any]] = defaultdict(lambda: {"label": "", "total": 0, "billable": 0})
    for entry, project, client_name, category_name in (await session.execute(stmt)).all():
        assert entry.ended_at is not None
        for day, seconds in _day_segments(max(entry.started_at, lo), min(entry.ended_at, hi), zone):
            if group_by == "day":
                key, label = day.isoformat(), day.isoformat()
            elif group_by == "week":
                offset = day.weekday() if week_start == "monday" else (day.weekday() + 1) % 7
                key = label = (day - timedelta(days=offset)).isoformat()
            elif group_by == "project":
                key, label = str(project.id), project.name
            elif group_by == "client":
                key, label = str(project.client_id), client_name
            else:
                key = label = category_name or "Uncategorised"
            row = totals[key]
            row["label"] = label
            row["total"] += seconds
            row["billable"] += seconds if entry.billable else 0
    return [
        {"key": k, "label": v["label"], "total_seconds": v["total"], "billable_seconds": v["billable"],
         "non_billable_seconds": v["total"] - v["billable"], "hours": round(v["total"] / 3600, 2)}
        for k, v in sorted(totals.items())
    ]  # fmt: skip


def _csv_cell(value: Any) -> str:
    """Neutralise spreadsheet formulas in user-entered text (CSV injection)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


async def export_csv(session: AsyncSession, *, start: date, end: date, tz: str) -> str:
    zone = ZoneInfo(tz)
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    stmt = (
        select(TimeEntry, Project.name, Task.title)
        .join(Project, Project.id == TimeEntry.project_id)
        .outerjoin(Task, Task.id == TimeEntry.task_id)
        .where(TimeEntry.ended_at.is_not(None), TimeEntry.started_at >= lo, TimeEntry.started_at < hi)
        .order_by(TimeEntry.started_at)
    )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["date", "start", "end", "hours", "project", "task", "billable", "note"])
    for entry, project_name, task_title in (await session.execute(stmt)).all():
        assert entry.ended_at is not None
        started, ended = entry.started_at.astimezone(zone), entry.ended_at.astimezone(zone)
        writer.writerow(
            [started.date().isoformat(), started.strftime("%H:%M"), ended.strftime("%H:%M"),
             round((entry.duration_seconds or 0) / 3600, 2), _csv_cell(project_name), _csv_cell(task_title),
             "yes" if entry.billable else "no", _csv_cell(entry.note)]
        )  # fmt: skip
    return out.getvalue()
