import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, field_validator

from app.core.http import CurrencyCode, Money, MoneyOut, RequestModel, ResponseModel
from app.modules.leads.schemas import PlatformRef

PricingType = Literal["fixed", "hourly"]
HourlyRate = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Url = Annotated[str, Field(max_length=2000)]
ActiveStatus = Literal["submitted", "viewed", "interviewing", "negotiating"]
AnyStatus = Literal[
    "draft", "submitted", "viewed", "interviewing", "negotiating",
    "accepted", "rejected", "withdrawn", "expired",
]  # fmt: skip


class ProposalCreate(RequestModel):
    platform_id: uuid.UUID
    client_id: uuid.UUID | None = None
    lead_id: uuid.UUID | None = None
    service_category_id: uuid.UUID | None = None
    job_title: Annotated[str, Field(min_length=1, max_length=300)]
    job_description: str | None = None
    job_url: Url | None = None
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    external_url: Url | None = None
    pricing_type: PricingType = "fixed"
    proposed_amount: Money | None = None
    hourly_rate: HourlyRate | None = None
    currency: CurrencyCode | None = None
    connects_used: Annotated[int, Field(ge=0, le=32767)] | None = None
    cover_letter: Annotated[str, Field(min_length=1)]
    submitted_at: AwareDatetime | None = None
    status: Literal["draft", "submitted"] = "draft"


class ProposalPatch(RequestModel):
    """Cover letters change through versions, status through /status.
    platform_id, external_id and external_url are immutable (BR-11)."""

    client_id: uuid.UUID | None = None
    lead_id: uuid.UUID | None = None
    service_category_id: uuid.UUID | None = None
    job_title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    job_description: str | None = None
    job_url: Url | None = None
    pricing_type: PricingType | None = None
    proposed_amount: Money | None = None
    hourly_rate: HourlyRate | None = None
    currency: CurrencyCode | None = None
    connects_used: Annotated[int, Field(ge=0, le=32767)] | None = None
    expires_at: AwareDatetime | None = None


class VersionCreate(RequestModel):
    cover_letter: Annotated[str, Field(min_length=1)]
    amount: Money | None = None
    hourly_rate: HourlyRate | None = None
    change_note: str | None = None


class StatusIn(RequestModel):
    to_status: AnyStatus
    occurred_at: AwareDatetime | None = None
    notes: str | None = None
    amount: Money | None = None
    reason: str | None = None
    source: Literal["manual"] = "manual"


class ReopenIn(RequestModel):
    to_status: ActiveStatus = "submitted"
    notes: str | None = None


class EventCreate(RequestModel):
    event_type: Literal["interview", "negotiation", "message", "note"]
    occurred_at: AwareDatetime | None = None
    notes: str | None = None
    amount: Money | None = None
    details: dict[str, Any] | None = None

    @field_validator("details")
    @classmethod
    def _small(cls, v: dict[str, Any] | None) -> dict[str, Any] | None:
        if v is not None and len(str(v)) > 8000:
            raise ValueError("details is too large.")
        return v


class ProposalOut(ResponseModel):
    id: uuid.UUID
    platform: PlatformRef
    client_id: uuid.UUID | None
    lead_id: uuid.UUID | None
    service_category_id: uuid.UUID | None
    job_title: str
    job_description: str | None
    job_url: str | None
    pricing_type: str
    proposed_amount: MoneyOut | None
    hourly_rate: Decimal | None
    currency: str
    connects_used: int | None
    status: str
    status_source: str
    submitted_at: datetime | None
    status_changed_at: datetime
    expires_at: datetime | None
    closed_reason: str | None
    current_version: int
    external_id: str | None
    external_url: str | None
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class VersionOut(ResponseModel):
    id: uuid.UUID
    version_no: int
    cover_letter: str
    amount: Decimal | None
    currency: str | None
    hourly_rate: Decimal | None
    change_note: str | None
    submitted: bool
    created_at: datetime


class EventOut(ResponseModel):
    id: uuid.UUID
    event_type: str
    from_status: str | None
    to_status: str | None
    source: str
    occurred_at: datetime
    amount: Decimal | None
    currency: str | None
    details: dict[str, Any] | None
    notes: str | None


class ProposalDetail(ProposalOut):
    current: VersionOut
    events: list[EventOut]


class StatusOut(ResponseModel):
    id: uuid.UUID
    status: str
    status_source: str
    event: EventOut


class FunnelGroup(ResponseModel):
    key: str
    submitted: int
    viewed: int
    interviewing: int
    accepted: int
    viewed_rate: float
    interview_rate: float
    accepted_rate: float


class ConversionOut(ResponseModel):
    group_by: str
    date_from: date | None
    date_to: date | None
    groups: list[FunnelGroup]
    totals: FunnelGroup
    formula: str
    viewed_rate_note: str
