import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import EmailStr, Field

from app.core.http import Money, MoneyOut, RequestModel, ResponseModel
from app.modules.clients.schemas import ClientOut, ContactOut

LeadStatus = Literal["new", "contacted", "qualified", "proposal_sent", "negotiating", "won", "lost"]
Url = Annotated[str, Field(max_length=2000)]


class LeadCreate(RequestModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    contact_name: Annotated[str, Field(max_length=160)] | None = None
    contact_email: EmailStr | None = None
    contact_phone: Annotated[str, Field(max_length=40)] | None = None
    company: Annotated[str, Field(max_length=160)] | None = None
    description: str | None = None
    platform_id: uuid.UUID
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    external_url: Url | None = None
    service_category_id: uuid.UUID | None = None
    potential_value: Money | None = None
    follow_up_date: date | None = None


class LeadPatch(RequestModel):
    """platform_id, external_id and external_url are immutable once set (BR-11)."""

    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    contact_name: Annotated[str, Field(max_length=160)] | None = None
    contact_email: EmailStr | None = None
    contact_phone: Annotated[str, Field(max_length=40)] | None = None
    company: Annotated[str, Field(max_length=160)] | None = None
    description: str | None = None
    service_category_id: uuid.UUID | None = None
    potential_value: Money | None = None
    status: LeadStatus | None = None
    lost_reason: str | None = None
    follow_up_date: date | None = None


class ConvertIn(RequestModel):
    client_name: Annotated[str, Field(min_length=1, max_length=160)] | None = None
    copy_contact: bool = True


class PlatformRef(ResponseModel):
    id: uuid.UUID
    code: str
    name: str


class LeadOut(ResponseModel):
    id: uuid.UUID
    title: str
    contact_name: str | None
    contact_email: str | None
    contact_phone: str | None
    company: str | None
    description: str | None
    platform: PlatformRef
    external_id: str | None
    external_url: str | None
    service_category_id: uuid.UUID | None
    potential_value: MoneyOut | None
    status: str
    lost_reason: str | None
    follow_up_date: date | None
    client_id: uuid.UUID | None
    converted_at: datetime | None
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class ConvertOut(ResponseModel):
    lead: LeadOut
    client: ClientOut
    contact: ContactOut | None
