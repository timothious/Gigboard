import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from app.core.http import CurrencyCode, RequestModel, ResponseModel

Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
PlatformKind = Literal["marketplace", "social", "direct", "email", "other"]


class PlatformCreate(RequestModel):
    code: Annotated[str, Field(pattern=r"^[a-z0-9_]{1,40}$")]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    kind: PlatformKind
    fee_percent: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None
    color: Color | None = None


class PlatformPatch(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    kind: PlatformKind | None = None
    fee_percent: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None
    color: Color | None = None
    is_active: bool | None = None


class PlatformOut(ResponseModel):
    id: uuid.UUID
    code: str
    name: str
    kind: str
    fee_percent: Decimal | None
    color: str | None
    is_active: bool
    is_system: bool


class CategoryCreate(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]


class ServiceCategoryCreate(CategoryCreate):
    parent_id: uuid.UUID | None = None


class ExpenseCategoryCreate(CategoryCreate):
    is_tax_deductible: bool | None = None


class CategoryPatch(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    is_active: bool | None = None


class ServiceCategoryPatch(CategoryPatch):
    parent_id: uuid.UUID | None = None


class ExpenseCategoryPatch(CategoryPatch):
    is_tax_deductible: bool | None = None


class ServiceCategoryOut(ResponseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    is_active: bool


class ExpenseCategoryOut(ResponseModel):
    id: uuid.UUID
    name: str
    is_active: bool
    is_tax_deductible: bool | None


class TagCreate(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=60)]
    color: Color | None = None


class TagPatch(RequestModel):
    name: Annotated[str, Field(min_length=1, max_length=60)] | None = None
    color: Color | None = None


class TagOut(ResponseModel):
    id: uuid.UUID
    name: str
    color: str | None


class TagsPut(RequestModel):
    tag_ids: list[uuid.UUID]


class CurrencyPatch(RequestModel):
    symbol: Annotated[str, Field(max_length=8)] | None = None
    is_enabled: bool | None = None


class CurrencyOut(ResponseModel):
    code: str
    name: str
    symbol: str | None
    minor_unit: int
    is_enabled: bool


class ExchangeRateCreate(RequestModel):
    from_currency: CurrencyCode
    to_currency: CurrencyCode
    rate: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=8)]
    rate_date: date


class ExchangeRateOut(ResponseModel):
    id: uuid.UUID
    from_currency: str
    to_currency: str
    rate: Decimal
    rate_date: date
    source: str


class RateSuggestion(ResponseModel):
    from_currency: str
    to_currency: str
    rate: Decimal | None
    rate_date: date | None
