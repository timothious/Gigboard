from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import Field, field_validator

from app.core.http import CurrencyCode, RequestModel, ResponseModel


class SettingsPatch(RequestModel):
    base_currency: CurrencyCode | None = None
    timezone: str | None = None
    theme: Literal["light", "dark", "system"] | None = None
    date_format: Literal["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"] | None = None
    week_start: Literal["monday", "sunday"] | None = None
    proposal_ttl_days: Annotated[int, Field(ge=1, le=365)] | None = None
    backup_encrypt: bool | None = None
    auto_lock_minutes: Annotated[int, Field(ge=0, le=480)] | None = None  # 0 means never

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, v: str | None) -> str | None:
        if v is not None and v not in available_timezones():
            raise ValueError("Unknown IANA timezone.")
        return v


class BusinessProfile(RequestModel):
    name: Annotated[str, Field(max_length=160)] = ""
    address: Annotated[str, Field(max_length=500)] = ""
    tax_id: Annotated[str, Field(max_length=60)] = ""
    payment_instructions: Annotated[str, Field(max_length=1000)] = ""
    invoice_prefix: Annotated[str, Field(max_length=10)] = "INV"
    invoice_next_seq: Annotated[int, Field(ge=1)] = 1
    default_payment_terms_days: Annotated[int, Field(ge=0, le=365)] = 14


class BusinessProfileOut(ResponseModel, BusinessProfile):
    pass
