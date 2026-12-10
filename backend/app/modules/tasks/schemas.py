import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.core.http import RequestModel, ResponseModel

Priority = Literal["low", "medium", "high", "urgent"]
Status = Literal["todo", "in_progress", "in_review", "blocked", "completed"]
Hours = Annotated[Decimal, Field(ge=0, max_digits=7, decimal_places=2)]


class Recurrence(RequestModel):
    """Repeat every N days, weeks or months: finishing the task creates the next one (FR-079)."""

    every: Annotated[int, Field(ge=1, le=365)] = 1
    unit: Literal["day", "week", "month"]


def _ordered(v: "TaskCreate | TaskPatch") -> "TaskCreate | TaskPatch":
    if v.start_date and v.due_date and v.due_date < v.start_date:
        raise ValueError("due_date must not be before start_date.")
    return v


class TaskCreate(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=300)]
    description: str | None = None
    project_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    priority: Priority = "medium"
    start_date: date | None = None
    due_date: date | None = None
    estimated_hours: Hours | None = None
    recurrence: Recurrence | None = None
    parent_task_id: uuid.UUID | None = (
        None  # makes this a subtask; project and milestone then follow the parent
    )

    _check = model_validator(mode="after")(_ordered)


class TaskPatch(RequestModel):
    """Status changes go through /status and /move; actual hours come from time entries."""

    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    description: str | None = None
    project_id: uuid.UUID | None = None
    milestone_id: uuid.UUID | None = None
    priority: Priority | None = None
    start_date: date | None = None
    due_date: date | None = None
    estimated_hours: Hours | None = None
    recurrence: Recurrence | None = None

    _check = model_validator(mode="after")(_ordered)


class StatusIn(RequestModel):
    to_status: Status
    note: str | None = None
    blocked_reason: Annotated[str, Field(min_length=1)] | None = None


class MoveIn(RequestModel):
    """Drag-and-drop: the card lands in `status`, below `after_id` and above `before_id`."""

    status: Status
    after_id: uuid.UUID | None = None
    before_id: uuid.UUID | None = None


class TaskOut(ResponseModel):
    id: uuid.UUID
    project_id: uuid.UUID | None
    milestone_id: uuid.UUID | None
    title: str
    description: str | None
    priority: str
    status: str
    blocked_reason: str | None
    start_date: date | None
    due_date: date | None
    estimated_hours: float | None
    actual_hours: float
    overdue: bool
    parent_task_id: uuid.UUID | None
    recurrence: Recurrence | None
    subtasks_total: int
    subtasks_done: int
    checklist_total: int
    checklist_done: int
    completed_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class HistoryOut(ResponseModel):
    id: uuid.UUID
    field: str
    from_value: str | None
    to_value: str
    changed_at: datetime
    note: str | None
    source: str


class BoardColumn(ResponseModel):
    status: str
    tasks: list[TaskOut]


class TaskStatusOut(TaskOut):
    history_entry: HistoryOut | None


class ChecklistItemCreate(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=300)]


class ChecklistItemPatch(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    done: bool | None = None


class ChecklistItemOut(ResponseModel):
    id: uuid.UUID
    title: str
    done: bool
    position: int
