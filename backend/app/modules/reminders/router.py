import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.http import Page, PageParams, paginate
from app.modules.auth.deps import CurrentAuthDep
from app.modules.reminders import service
from app.modules.reminders.schemas import ReminderCreate, ReminderOut, ReminderPatch
from app.modules.settings import service as settings_service

router = APIRouter(prefix="/reminders", tags=["reminders"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _tz(session: AsyncSession, auth: CurrentAuthDep) -> str:
    return str(await settings_service.get_value(session, auth.user, "timezone"))


@router.get("")
async def list_reminders(
    session: SessionDep,
    auth: CurrentAuthDep,
    params: Annotated[PageParams, Depends()],
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    include_done: bool = False,
) -> Page[ReminderOut]:
    tz = await _tz(session, auth)
    today = clock.today(tz)
    stmt = service.list_stmt(start=date_from, end=date_to, include_done=include_done, tz=tz)
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[service.to_out(r[0], tz, today) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("", status_code=201)
async def create_reminder(
    body: ReminderCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> ReminderOut:
    tz = await _tz(session, auth)
    reminder = await service.create(session, body, tz)
    response.headers["Location"] = f"/api/v1/reminders/{reminder.id}"
    return service.to_out(reminder, tz, clock.today(tz))


@router.get("/{reminder_id}")
async def get_reminder(reminder_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep) -> ReminderOut:
    tz = await _tz(session, auth)
    return service.to_out(await service.get(session, reminder_id), tz, clock.today(tz))


@router.patch("/{reminder_id}")
async def patch_reminder(
    reminder_id: uuid.UUID, body: ReminderPatch, session: SessionDep, auth: CurrentAuthDep
) -> ReminderOut:
    tz = await _tz(session, auth)
    reminder = await service.update(session, await service.get(session, reminder_id), body, tz)
    return service.to_out(reminder, tz, clock.today(tz))


@router.delete("/{reminder_id}", status_code=204)
async def delete_reminder(reminder_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete(session, await service.get(session, reminder_id))
