import uuid
from datetime import date, datetime, time
from typing import Annotated

from pydantic import Field

from app.core.http import RequestModel, ResponseModel

Title = Annotated[str, Field(min_length=1, max_length=200)]


class ReminderCreate(RequestModel):
    """Dates and times are the owner's local ones; the server stores the instant (BR-23)."""

    title: Title
    notes: str | None = None
    remind_on: date
    remind_time: time | None = None  # None: an all-day reminder


class ReminderPatch(RequestModel):
    title: Title | None = None
    notes: str | None = None
    remind_on: date | None = None
    remind_time: time | None = None
    all_day: bool | None = None  # true clears the time
    done: bool | None = None


class ReminderOut(ResponseModel):
    id: uuid.UUID
    title: str
    notes: str | None
    remind_on: date
    remind_time: time | None
    all_day: bool
    done: bool
    done_at: datetime | None
    overdue: bool
    created_at: datetime
