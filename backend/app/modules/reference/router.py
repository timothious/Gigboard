import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.entities import get_entity
from app.core.errors import AppError
from app.core.http import CurrencyCode, Page, PageParams, apply_sort, paginate
from app.modules.auth.deps import CurrentAuthDep
from app.modules.reference import service
from app.modules.reference.models import (
    Currency,
    ExchangeRate,
    ExpenseCategory,
    Platform,
    ServiceCategory,
    Tag,
)
from app.modules.reference.schemas import (
    CurrencyOut,
    CurrencyPatch,
    ExchangeRateCreate,
    ExchangeRateOut,
    ExpenseCategoryCreate,
    ExpenseCategoryOut,
    ExpenseCategoryPatch,
    PlatformCreate,
    PlatformOut,
    PlatformPatch,
    RateSuggestion,
    ServiceCategoryCreate,
    ServiceCategoryOut,
    ServiceCategoryPatch,
    TagCreate,
    TagOut,
    TagPatch,
    TagsPut,
)
from app.modules.settings import service as settings_service

router = APIRouter(tags=["reference"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]

# Reference lists are small and bounded, so they return plain arrays rather than the paged envelope.


@router.get("/platforms")
async def list_platforms(session: SessionDep) -> list[PlatformOut]:
    rows = await service.list_all(session, Platform, Platform.name)
    return [PlatformOut.model_validate(r) for r in rows]


@router.post("/platforms", status_code=201)
async def create_platform(body: PlatformCreate, session: SessionDep) -> PlatformOut:
    return PlatformOut.model_validate(await service.create(session, Platform(**body.model_dump())))


@router.patch("/platforms/{platform_id}")
async def patch_platform(platform_id: uuid.UUID, body: PlatformPatch, session: SessionDep) -> PlatformOut:
    row = await service.get_or_404(session, Platform, platform_id, "Platform")
    changes = body.model_dump(exclude_unset=True)
    await service.patch(session, row, changes, not_null=("name", "kind", "is_active"))
    return PlatformOut.model_validate(row)


@router.delete("/platforms/{platform_id}", status_code=204)
async def delete_platform(platform_id: uuid.UUID, session: SessionDep) -> None:
    row = await service.get_or_404(session, Platform, platform_id, "Platform")
    if row.is_system:
        raise AppError(409, "conflict", "Built-in platforms cannot be deleted. Deactivate instead.")
    await service.delete_unused(session, row, "Platform")


@router.get("/service-categories")
async def list_service_categories(session: SessionDep) -> list[ServiceCategoryOut]:
    rows = await service.list_all(session, ServiceCategory, ServiceCategory.name)
    return [ServiceCategoryOut.model_validate(r) for r in rows]


@router.post("/service-categories", status_code=201)
async def create_service_category(body: ServiceCategoryCreate, session: SessionDep) -> ServiceCategoryOut:
    row = ServiceCategory(**body.model_dump())
    return ServiceCategoryOut.model_validate(await service.create(session, row))


@router.patch("/service-categories/{category_id}")
async def patch_service_category(
    category_id: uuid.UUID, body: ServiceCategoryPatch, session: SessionDep
) -> ServiceCategoryOut:
    row = await service.get_or_404(session, ServiceCategory, category_id, "Category")
    await service.patch(session, row, body.model_dump(exclude_unset=True), not_null=("name", "is_active"))
    return ServiceCategoryOut.model_validate(row)


@router.delete("/service-categories/{category_id}", status_code=204)
async def delete_service_category(category_id: uuid.UUID, session: SessionDep) -> None:
    row = await service.get_or_404(session, ServiceCategory, category_id, "Category")
    await service.delete_unused(session, row, "Category")


@router.get("/expense-categories")
async def list_expense_categories(session: SessionDep) -> list[ExpenseCategoryOut]:
    rows = await service.list_all(session, ExpenseCategory, ExpenseCategory.name)
    return [ExpenseCategoryOut.model_validate(r) for r in rows]


@router.post("/expense-categories", status_code=201)
async def create_expense_category(body: ExpenseCategoryCreate, session: SessionDep) -> ExpenseCategoryOut:
    row = ExpenseCategory(**body.model_dump())
    return ExpenseCategoryOut.model_validate(await service.create(session, row))


@router.patch("/expense-categories/{category_id}")
async def patch_expense_category(
    category_id: uuid.UUID, body: ExpenseCategoryPatch, session: SessionDep
) -> ExpenseCategoryOut:
    row = await service.get_or_404(session, ExpenseCategory, category_id, "Category")
    await service.patch(session, row, body.model_dump(exclude_unset=True), not_null=("name", "is_active"))
    return ExpenseCategoryOut.model_validate(row)


@router.delete("/expense-categories/{category_id}", status_code=204)
async def delete_expense_category(category_id: uuid.UUID, session: SessionDep) -> None:
    row = await service.get_or_404(session, ExpenseCategory, category_id, "Category")
    await service.delete_unused(session, row, "Category")


@router.get("/tags")
async def list_tags(session: SessionDep) -> list[TagOut]:
    return [TagOut.model_validate(r) for r in await service.list_all(session, Tag, Tag.name)]


@router.post("/tags", status_code=201)
async def create_tag(body: TagCreate, session: SessionDep) -> TagOut:
    return TagOut.model_validate(await service.create(session, Tag(**body.model_dump())))


@router.patch("/tags/{tag_id}")
async def patch_tag(tag_id: uuid.UUID, body: TagPatch, session: SessionDep) -> TagOut:
    row = await service.get_or_404(session, Tag, tag_id, "Tag")
    await service.patch(session, row, body.model_dump(exclude_unset=True), not_null=("name",))
    return TagOut.model_validate(row)


@router.delete("/tags/{tag_id}", status_code=204)
async def delete_tag(tag_id: uuid.UUID, session: SessionDep) -> None:
    row = await service.get_or_404(session, Tag, tag_id, "Tag")
    await service.delete_unused(session, row, "Tag")


@router.put("/{entity_type}/{entity_id}/tags")
async def put_tags(
    entity_type: str, entity_id: uuid.UUID, body: TagsPut, session: SessionDep
) -> list[TagOut]:
    entity, _ = await get_entity(session, entity_type, entity_id)
    tags = await service.set_tags(session, entity.type, entity_id, body.tag_ids)
    return [TagOut.model_validate(t) for t in tags]


@router.get("/currencies")
async def list_currencies(session: SessionDep) -> list[CurrencyOut]:
    rows = await service.list_all(session, Currency, Currency.code)
    return [CurrencyOut.model_validate(r) for r in rows]


@router.patch("/currencies/{code}")
async def patch_currency(
    code: CurrencyCode, body: CurrencyPatch, auth: CurrentAuthDep, session: SessionDep
) -> CurrencyOut:
    base = await settings_service.get_value(session, auth.user, "base_currency")
    cur = await service.patch_currency(session, code, body.model_dump(exclude_unset=True), base)
    return CurrencyOut.model_validate(cur)


@router.get("/exchange-rates")
async def list_exchange_rates(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    from_currency: CurrencyCode | None = None,
    to_currency: CurrencyCode | None = None,
) -> Page[ExchangeRateOut]:
    stmt = select(ExchangeRate)
    if from_currency:
        stmt = stmt.where(ExchangeRate.from_currency == from_currency)
    if to_currency:
        stmt = stmt.where(ExchangeRate.to_currency == to_currency)
    stmt = apply_sort(
        stmt, params.sort, {"rate_date": ExchangeRate.rate_date},
        (ExchangeRate.rate_date.desc(), ExchangeRate.id),
    )  # fmt: skip
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[ExchangeRateOut.model_validate(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("/exchange-rates", status_code=201)
async def create_exchange_rate(
    body: ExchangeRateCreate, response: Response, session: SessionDep
) -> ExchangeRateOut:
    row = await service.create_rate(session, ExchangeRate(**body.model_dump()))
    response.headers["Location"] = f"/api/v1/exchange-rates/{row.id}"
    return ExchangeRateOut.model_validate(row)


@router.get("/exchange-rates/suggest")
async def suggest_exchange_rate(
    session: SessionDep,
    auth: CurrentAuthDep,
    from_: Annotated[CurrencyCode, Query(alias="from")],
    to: CurrencyCode,
    on: Annotated[date | None, Query(alias="date")] = None,
) -> RateSuggestion:
    tz = await settings_service.get_value(session, auth.user, "timezone")
    row = await service.suggest_rate(session, from_, to, on or clock.today(tz))
    return RateSuggestion(
        from_currency=from_, to_currency=to,
        rate=row.rate if row else None, rate_date=row.rate_date if row else None,
    )  # fmt: skip
