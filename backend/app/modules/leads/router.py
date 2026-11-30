import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.http import Page, PageParams, apply_sort, money_out, paginate, set_etag
from app.modules.auth.deps import CurrentAuthDep
from app.modules.clients.schemas import ClientOut, ContactOut
from app.modules.leads import service
from app.modules.leads.models import Lead
from app.modules.leads.schemas import ConvertIn, ConvertOut, LeadCreate, LeadOut, LeadPatch
from app.modules.settings import service as settings_service

router = APIRouter(prefix="/leads", tags=["leads"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]

SORTABLE = {
    "title": Lead.title,
    "company": Lead.company,
    "status": Lead.status,
    "potential_value": Lead.potential_value,
    "follow_up_date": Lead.follow_up_date,
    "created_at": Lead.created_at,
    "updated_at": Lead.updated_at,
}


def lead_out(lead: Lead) -> LeadOut:
    data = {c: getattr(lead, c) for c in LeadOut.model_fields if c not in ("platform", "potential_value")}
    return LeadOut(
        **data,
        platform=lead.platform,
        potential_value=money_out(lead.potential_value, lead.currency),
    )


@router.get("")
async def list_leads(
    session: SessionDep,
    auth: CurrentAuthDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    status: str | None = None,
    platform_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    follow_up_date__lte: date | None = None,
    follow_up_date__gte: date | None = None,
    potential_value__gte: Decimal | None = None,
    potential_value__lte: Decimal | None = None,
    overdue: bool = False,
    include_archived: bool = False,
) -> Page[LeadOut]:
    overdue_before = None
    if overdue:
        tz = await settings_service.get_value(session, auth.user, "timezone")
        overdue_before = clock.today(tz)
    stmt = service.list_stmt(
        q=q, status=status, platform_id=platform_id, client_id=client_id,
        follow_up_lte=follow_up_date__lte, follow_up_gte=follow_up_date__gte,
        value_gte=potential_value__gte, value_lte=potential_value__lte,
        overdue_before=overdue_before, include_archived=include_archived,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, SORTABLE, (Lead.created_at.desc(), Lead.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[lead_out(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.post("", status_code=201)
async def create_lead(body: LeadCreate, response: Response, session: SessionDep) -> LeadOut:
    lead = await service.create(session, body)
    response.headers["Location"] = f"/api/v1/leads/{lead.id}"
    set_etag(response, lead.version)
    return lead_out(lead)


@router.get("/{lead_id}")
async def get_lead(lead_id: uuid.UUID, response: Response, session: SessionDep) -> LeadOut:
    lead = await service.get(session, lead_id)
    set_etag(response, lead.version)
    return lead_out(lead)


@router.patch("/{lead_id}")
async def patch_lead(
    lead_id: uuid.UUID, body: LeadPatch, response: Response, session: SessionDep, if_match: IfMatch = None
) -> LeadOut:
    lead = await service.get(session, lead_id)
    await service.update(session, lead, body, if_match)
    set_etag(response, lead.version)
    return lead_out(lead)


@router.post("/{lead_id}/archive")
async def archive_lead(lead_id: uuid.UUID, session: SessionDep) -> LeadOut:
    return lead_out(await service.set_archived(session, await service.get(session, lead_id), True))


@router.post("/{lead_id}/unarchive")
async def unarchive_lead(lead_id: uuid.UUID, session: SessionDep) -> LeadOut:
    return lead_out(await service.set_archived(session, await service.get(session, lead_id), False))


@router.post("/{lead_id}/convert", status_code=201)
async def convert_lead(
    lead_id: uuid.UUID, response: Response, session: SessionDep, body: ConvertIn | None = None
) -> ConvertOut:
    lead, client, contact, created = await service.convert(session, lead_id, body or ConvertIn())
    if not created:
        response.status_code = 200
    return ConvertOut(
        lead=lead_out(lead),
        client=ClientOut.model_validate(client),
        contact=ContactOut.model_validate(contact) if contact else None,
    )
