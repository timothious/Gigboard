import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.core.http import CurrencyCode, Money, MoneyAmount, MoneyOut, RequestModel, ResponseModel

PricingModel = Literal["fixed", "hourly", "retainer"]
HourlyRate = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Url = Annotated[str, Field(max_length=2000)]
ProjectStatus = Literal["planned", "active", "on_hold", "completed", "cancelled"]


def _dates_ordered(v: "ProjectCreate | ProjectPatch") -> "ProjectCreate | ProjectPatch":
    if v.start_date and v.deadline and v.deadline < v.start_date:  # AC-PRJ-02
        raise ValueError("deadline must not be before start_date.")
    return v


class ProjectCreate(RequestModel):
    client_id: uuid.UUID
    name: Annotated[str, Field(min_length=1, max_length=200)]
    description: str | None = None
    pricing_model: PricingModel = "fixed"
    budget: Money | None = None
    hourly_rate: HourlyRate | None = None
    currency: CurrencyCode | None = None
    status: Literal["planned", "active"] = "planned"
    start_date: date | None = None
    deadline: date | None = None
    platform_id: uuid.UUID | None = None
    service_category_id: uuid.UUID | None = None
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    external_url: Url | None = None

    _check = model_validator(mode="after")(_dates_ordered)


class ProjectPatch(RequestModel):
    """Client, platform and external ids are fixed at creation (BR-11); status has its own endpoint."""

    name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    description: str | None = None
    pricing_model: PricingModel | None = None
    budget: Money | None = None
    hourly_rate: HourlyRate | None = None
    currency: CurrencyCode | None = None
    start_date: date | None = None
    deadline: date | None = None
    service_category_id: uuid.UUID | None = None

    _check = model_validator(mode="after")(_dates_ordered)


class StatusIn(RequestModel):
    to_status: ProjectStatus
    override: bool = False


class MilestoneSeed(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    due_date: date | None = None


class FromProposalIn(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    start_date: date | None = None
    deadline: date | None = None
    milestones: list[MilestoneSeed] = []

    _check = model_validator(mode="after")(_dates_ordered)


class Progress(ResponseModel):
    percent: int
    tasks_total: int
    tasks_completed: int
    estimated_hours: float
    actual_hours: float
    variance_percent: float | None


class ProjectOut(ResponseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    proposal_id: uuid.UUID | None
    platform_id: uuid.UUID | None
    service_category_id: uuid.UUID | None
    name: str
    description: str | None
    pricing_model: str
    budget: MoneyOut | None
    hourly_rate: Decimal | None
    currency: str
    status: str
    start_date: date | None
    deadline: date | None
    completed_at: datetime | None
    external_id: str | None
    external_url: str | None
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime
    progress: Progress


class MilestoneCreate(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    description: str | None = None
    due_date: date | None = None
    amount: MoneyAmount | None = None


class MilestonePatch(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    description: str | None = None
    due_date: date | None = None
    amount: MoneyAmount | None = None
    status: Literal["not_started", "in_progress", "completed"] | None = None


class ReorderIn(RequestModel):
    ordered_ids: list[uuid.UUID]


class MilestoneOut(ResponseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: str | None
    sort_order: int
    due_date: date | None
    amount: Decimal | None
    status: str
    completed_at: datetime | None
    overdue: bool
    progress_percent: int
    tasks_total: int
    tasks_completed: int
