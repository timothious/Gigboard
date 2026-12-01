import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError
from app.core.http import Page, PageParams, apply_sort, paginate
from app.modules.auth.deps import CurrentAuthDep
from app.modules.settings import service as settings_service
from app.modules.time import service
from app.modules.time.models import TimeEntry
from app.modules.time.schemas import (
    EntryCreate,
    EntryPatch,
    ReportOut,
    ReportRow,
    TimeEntryOut,
    TimerStart,
)

router = APIRouter(tags=["time"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
MAX_RANGE_DAYS = 400


def _out(entry: TimeEntry, warnings: list[str] | None = None) -> TimeEntryOut:
    return TimeEntryOut.model_validate(entry).model_copy(update={"warnings": warnings or []})


def _range(start: date, end: date) -> None:
    if end < start or (end - start).days > MAX_RANGE_DAYS:
        raise AppError(
            400, "bad_request", f"'from' must not be after 'to', and the range at most {MAX_RANGE_DAYS} days."
        )


@router.get("/time-entries")
async def list_entries(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    task_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    started_at__gte: datetime | None = None,
    started_at__lte: datetime | None = None,
    billable: bool | None = None,
) -> Page[TimeEntryOut]:
    stmt = service.list_stmt(
        task_id=task_id, project_id=project_id, started_gte=started_at__gte, started_lte=started_at__lte,
        billable=billable,
    )  # fmt: skip
    stmt = apply_sort(
        stmt, params.sort, {"started_at": TimeEntry.started_at}, (TimeEntry.started_at.desc(), TimeEntry.id)
    )
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[_out(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/time-entries", status_code=201)
async def create_entry(body: EntryCreate, session: SessionDep) -> TimeEntryOut:
    entry, warnings = await service.create(session, body)
    return _out(entry, warnings)


@router.patch("/time-entries/{entry_id}")
async def patch_entry(entry_id: uuid.UUID, body: EntryPatch, session: SessionDep) -> TimeEntryOut:
    entry, warnings = await service.update(session, await service.get(session, entry_id), body)
    return _out(entry, warnings)


@router.delete("/time-entries/{entry_id}", status_code=204)
async def delete_entry(entry_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete(session, await service.get(session, entry_id))


@router.get("/timer")
async def current_timer(session: SessionDep) -> TimeEntryOut | None:
    entry = await service.current(session)
    return _out(entry) if entry else None


@router.post("/timer/start", status_code=201)
async def start_timer(body: TimerStart, session: SessionDep) -> TimeEntryOut:
    return _out(await service.start(session, body))


@router.post("/timer/stop")
async def stop_timer(session: SessionDep) -> TimeEntryOut:
    return _out(await service.stop(session))


@router.get("/time/reports")
async def time_report(
    session: SessionDep,
    auth: CurrentAuthDep,
    group_by: Literal["day", "week", "project", "client", "category"],
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> ReportOut:
    _range(date_from, date_to)
    settings = await settings_service.get_all(session, auth.user)
    rows = await service.report(
        session, group_by=group_by, start=date_from, end=date_to, tz=settings["timezone"],
        week_start=settings["week_start"],
    )  # fmt: skip
    total = sum(r["total_seconds"] for r in rows)
    billable = sum(r["billable_seconds"] for r in rows)
    return ReportOut(
        group_by=group_by, date_from=date_from, date_to=date_to, rows=[ReportRow(**r) for r in rows],
        total_seconds=total, billable_seconds=billable, non_billable_seconds=total - billable,
    )  # fmt: skip


@router.get("/time/export.csv")
async def export_csv(
    session: SessionDep,
    auth: CurrentAuthDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
) -> Response:
    _range(date_from, date_to)
    tz = await settings_service.get_value(session, auth.user, "timezone")
    body = await service.export_csv(session, start=date_from, end=date_to, tz=tz)
    return Response(
        body, media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="time-entries.csv"'},
    )  # fmt: skip
