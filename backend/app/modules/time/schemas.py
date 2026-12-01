import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import AwareDatetime, Field, model_validator

from app.core.http import RequestModel, ResponseModel


class TimerStart(RequestModel):
    task_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    note: str | None = None
    stop_current: bool = False


class EntryCreate(RequestModel):
    """A manual entry: a start plus either an end or a duration."""

    task_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    duration_seconds: Annotated[int, Field(ge=1, le=86400)] | None = None
    billable: bool = True
    note: str | None = None

    @model_validator(mode="after")
    def _end_or_duration(self) -> "EntryCreate":
        if (self.ended_at is None) == (self.duration_seconds is None):
            raise ValueError("Provide either ended_at or duration_seconds.")
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at must not be before started_at.")
        return self


class EntryPatch(RequestModel):
    started_at: AwareDatetime | None = None
    ended_at: AwareDatetime | None = None
    billable: bool | None = None
    note: str | None = None


class TimeEntryOut(ResponseModel):
    id: uuid.UUID
    task_id: uuid.UUID | None
    project_id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    is_running: bool
    billable: bool
    note: str | None
    created_at: datetime
    updated_at: datetime
    warnings: list[str] = []


class ReportRow(ResponseModel):
    key: str
    label: str
    total_seconds: int
    billable_seconds: int
    non_billable_seconds: int
    hours: float


class ReportOut(ResponseModel):
    group_by: str
    date_from: date
    date_to: date
    rows: list[ReportRow]
    total_seconds: int
    billable_seconds: int
    non_billable_seconds: int
