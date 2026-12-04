import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import EmailStr, Field, field_validator

from app.core.http import CurrencyCode, RequestModel, ResponseModel

Website = Annotated[str, Field(max_length=2000, pattern=r"^https?://\S+$")]
Timezone = Annotated[str, Field(max_length=64)]


def _check_timezone(v: str | None) -> str | None:
    if v is not None and v not in available_timezones():
        raise ValueError("Unknown IANA timezone.")
    return v


class ClientBase(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=160)]
    company: Annotated[str, Field(max_length=160)] | None = None
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None = None
    timezone: Timezone | None = None
    website: Website | None = None
    acquisition_platform_id: uuid.UUID | None = None
    acquisition_note: str | None = None
    default_currency: CurrencyCode | None = None
    status: Literal["active", "inactive"] = "active"

    _tz = field_validator("timezone")(_check_timezone)


class ClientCreate(ClientBase):
    pass


class ClientPatch(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=160)] | None = None
    company: Annotated[str, Field(max_length=160)] | None = None
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None = None
    timezone: Timezone | None = None
    website: Website | None = None
    acquisition_platform_id: uuid.UUID | None = None
    acquisition_note: str | None = None
    default_currency: CurrencyCode | None = None
    status: Literal["active", "inactive"] | None = None

    _tz = field_validator("timezone")(_check_timezone)


class ContactBase(RequestModel):
    full_name: Annotated[str, Field(min_length=1, max_length=160)]
    role_title: Annotated[str, Field(max_length=120)] | None = None
    email: EmailStr | None = None
    phone: Annotated[str, Field(max_length=40)] | None = None
    linkedin_url: Website | None = None
    is_primary: bool = False


class ContactCreate(ContactBase):
    pass


class ContactPatch(RequestModel):
    full_name: Annotated[str, Field(min_length=1, max_length=160)] | None = None
    role_title: Annotated[str, Field(max_length=120)] | None = None
    email: EmailStr | None = None
    phone: Annotated[str, Field(max_length=40)] | None = None
    linkedin_url: Website | None = None
    is_primary: bool | None = None


class ContactOut(ResponseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    full_name: str
    role_title: str | None
    email: str | None
    phone: str | None
    linkedin_url: str | None
    is_primary: bool


class ClientOut(ResponseModel):
    id: uuid.UUID
    name: str
    company: str | None
    country: str | None
    timezone: str | None
    website: str | None
    acquisition_platform_id: uuid.UUID | None
    acquisition_note: str | None
    default_currency: str | None
    status: str
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class ClientRow(ClientOut):
    """FR-025: revenue and outstanding are in the base currency, from the stored payment rates."""

    total_revenue: Decimal
    outstanding: Decimal
    project_count: int


class ClientDetail(ClientRow):
    contacts: list[ContactOut]
