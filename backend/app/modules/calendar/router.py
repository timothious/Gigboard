from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError
from app.modules.auth.deps import CurrentAuthDep
from app.modules.calendar import service
from app.modules.calendar.schemas import CalendarItem
from app.modules.settings import service as settings_service

router = APIRouter(tags=["calendar"])


@router.get("/calendar")
async def calendar(
    session: Annotated[AsyncSession, Depends(get_session)],
    auth: CurrentAuthDep,
    date_from: Annotated[date, Query(alias="from")],
    date_to: Annotated[date, Query(alias="to")],
    types: str | None = None,
) -> list[CalendarItem]:
    if date_to < date_from or (date_to - date_from).days > 400:
        raise AppError(400, "bad_request", "'from' must not be after 'to', and the range at most 400 days.")
    wanted = types.split(",") if types else None
    if wanted and not set(wanted) <= set(service.TYPES):
        raise AppError(400, "bad_request", f"types must be among: {', '.join(service.TYPES)}.")
    tz = await settings_service.get_value(session, auth.user, "timezone")
    return [
        CalendarItem.model_validate(i) for i in await service.items(session, date_from, date_to, tz, wanted)
    ]
