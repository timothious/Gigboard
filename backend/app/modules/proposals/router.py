import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.http import Page, PageParams, apply_sort, money_out, paginate, set_etag
from app.modules.auth.deps import CurrentAuthDep
from app.modules.proposals import service
from app.modules.proposals.models import Proposal
from app.modules.proposals.schemas import (
    ConversionOut,
    EventCreate,
    EventOut,
    FunnelGroup,
    ProposalCreate,
    ProposalDetail,
    ProposalOut,
    ProposalPatch,
    ReopenIn,
    StatusIn,
    StatusOut,
    VersionCreate,
    VersionOut,
)
from app.modules.settings import service as settings_service

router = APIRouter(prefix="/proposals", tags=["proposals"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
IfMatch = Annotated[str | None, Header()]

SORTABLE = {
    "job_title": Proposal.job_title,
    "status": Proposal.status,
    "proposed_amount": Proposal.proposed_amount,
    "submitted_at": Proposal.submitted_at,
    "created_at": Proposal.created_at,
    "updated_at": Proposal.updated_at,
}
FORMULA = (
    "viewed_rate = reached viewed or later / submitted; interview_rate = reached interviewing or later "
    "/ submitted; accepted_rate = accepted / submitted. 'Submitted' means submitted or any later status."
)


def proposal_out(p: Proposal) -> ProposalOut:
    data = {f: getattr(p, f) for f in ProposalOut.model_fields if f not in ("platform", "proposed_amount")}
    return ProposalOut(
        **data,
        platform=p.platform,
        proposed_amount=money_out(p.proposed_amount, p.currency),
    )


async def _ttl(session: AsyncSession, auth: CurrentAuthDep) -> int:
    return int(await settings_service.get_value(session, auth.user, "proposal_ttl_days"))


@router.get("")
async def list_proposals(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    q: str | None = None,
    status__in: str | None = None,
    platform_id: uuid.UUID | None = None,
    client_id: uuid.UUID | None = None,
    lead_id: uuid.UUID | None = None,
    service_category_id: uuid.UUID | None = None,
    submitted_at__gte: datetime | None = None,
    submitted_at__lte: datetime | None = None,
    proposed_amount__gte: Decimal | None = None,
    proposed_amount__lte: Decimal | None = None,
    include_archived: bool = False,
) -> Page[ProposalOut]:
    stmt = service.list_stmt(
        q=q, statuses=status__in.split(",") if status__in else None, platform_id=platform_id,
        client_id=client_id, lead_id=lead_id, service_category_id=service_category_id,
        submitted_gte=submitted_at__gte, submitted_lte=submitted_at__lte,
        amount_gte=proposed_amount__gte, amount_lte=proposed_amount__lte,
        include_archived=include_archived,
    )  # fmt: skip
    stmt = apply_sort(stmt, params.sort, SORTABLE, (Proposal.created_at.desc(), Proposal.id))
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[proposal_out(r[0]) for r in rows],
        page=params.page, page_size=params.page_size, total=total, total_pages=pages,
    )  # fmt: skip


@router.get("/analytics/conversion")
async def conversion_analytics(
    session: SessionDep,
    auth: CurrentAuthDep,
    group_by: Literal["platform", "category", "month"] = "platform",
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ConversionOut:
    tz = await settings_service.get_value(session, auth.user, "timezone")
    rows = await service.conversion(session, group_by=group_by, tz=tz, date_from=date_from, date_to=date_to)

    def funnel(key: str, r: dict[str, Any]) -> FunnelGroup:
        n = r["submitted"]
        return FunnelGroup(
            key=key, submitted=n, viewed=r["viewed"], interviewing=r["interviewing"], accepted=r["accepted"],
            viewed_rate=round(r["viewed"] / n, 4) if n else 0.0,
            interview_rate=round(r["interviewing"] / n, 4) if n else 0.0,
            accepted_rate=round(r["accepted"] / n, 4) if n else 0.0,
        )  # fmt: skip

    totals = {k: sum(r[k] for r in rows) for k in ("submitted", "viewed", "interviewing", "accepted")}
    return ConversionOut(
        group_by=group_by, date_from=date_from, date_to=date_to,
        groups=[funnel(r["key"], r) for r in rows], totals=funnel("all", totals),
        formula=FORMULA, viewed_rate_note="partially manual data",
    )  # fmt: skip


@router.post("", status_code=201)
async def create_proposal(
    body: ProposalCreate, response: Response, session: SessionDep, auth: CurrentAuthDep
) -> ProposalOut:
    settings = await settings_service.get_all(session, auth.user)
    proposal = await service.create(
        session, body, base_currency=settings["base_currency"], ttl_days=settings["proposal_ttl_days"]
    )
    response.headers["Location"] = f"/api/v1/proposals/{proposal.id}"
    set_etag(response, proposal.version)
    return proposal_out(proposal)


@router.get("/{proposal_id}")
async def get_proposal(proposal_id: uuid.UUID, response: Response, session: SessionDep) -> ProposalDetail:
    proposal = await service.get(session, proposal_id)
    current = await service.get_version(session, proposal.id, proposal.current_version)
    events = await service.list_events(session, proposal.id, limit=10)
    set_etag(response, proposal.version)
    return ProposalDetail(
        **proposal_out(proposal).model_dump(),
        current=VersionOut.model_validate(current),
        events=[EventOut.model_validate(e) for e in events],
    )


@router.patch("/{proposal_id}")
async def patch_proposal(
    proposal_id: uuid.UUID,
    body: ProposalPatch,
    response: Response,
    session: SessionDep,
    if_match: IfMatch = None,
) -> ProposalOut:
    proposal = await service.get(session, proposal_id)
    await service.update(session, proposal, body, if_match)
    set_etag(response, proposal.version)
    return proposal_out(proposal)


@router.post("/{proposal_id}/archive")
async def archive_proposal(proposal_id: uuid.UUID, session: SessionDep) -> ProposalOut:
    proposal = await service.get(session, proposal_id)
    return proposal_out(await service.set_archived(session, proposal, True))


@router.post("/{proposal_id}/unarchive")
async def unarchive_proposal(proposal_id: uuid.UUID, session: SessionDep) -> ProposalOut:
    proposal = await service.get(session, proposal_id)
    return proposal_out(await service.set_archived(session, proposal, False))


@router.post("/{proposal_id}/duplicate", status_code=201)
async def duplicate_proposal(proposal_id: uuid.UUID, response: Response, session: SessionDep) -> ProposalOut:
    copy = await service.duplicate(session, proposal_id)
    response.headers["Location"] = f"/api/v1/proposals/{copy.id}"
    return proposal_out(copy)


@router.get("/{proposal_id}/versions")
async def list_versions(proposal_id: uuid.UUID, session: SessionDep) -> list[VersionOut]:
    await service.get(session, proposal_id)
    return [VersionOut.model_validate(v) for v in await service.list_versions(session, proposal_id)]


@router.post("/{proposal_id}/versions", status_code=201)
async def create_version(proposal_id: uuid.UUID, body: VersionCreate, session: SessionDep) -> VersionOut:
    return VersionOut.model_validate(await service.add_version(session, proposal_id, body))


@router.get("/{proposal_id}/versions/{version_no}")
async def get_version(proposal_id: uuid.UUID, version_no: int, session: SessionDep) -> VersionOut:
    return VersionOut.model_validate(await service.get_version(session, proposal_id, version_no))


@router.post("/{proposal_id}/status")
async def change_status(
    proposal_id: uuid.UUID, body: StatusIn, session: SessionDep, auth: CurrentAuthDep
) -> StatusOut:
    proposal, event = await service.transition(session, proposal_id, body, ttl_days=await _ttl(session, auth))
    return StatusOut(
        id=proposal.id, status=proposal.status, status_source=proposal.status_source,
        event=EventOut.model_validate(event),
    )  # fmt: skip


@router.post("/{proposal_id}/reopen")
async def reopen_proposal(
    proposal_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep, body: ReopenIn | None = None
) -> ProposalOut:
    proposal = await service.reopen(
        session, proposal_id, body or ReopenIn(), ttl_days=await _ttl(session, auth)
    )
    return proposal_out(proposal)


@router.get("/{proposal_id}/events")
async def list_events(proposal_id: uuid.UUID, session: SessionDep) -> list[EventOut]:
    await service.get(session, proposal_id)
    return [EventOut.model_validate(e) for e in await service.list_events(session, proposal_id)]


@router.post("/{proposal_id}/events", status_code=201)
async def create_event(
    proposal_id: uuid.UUID, body: EventCreate, session: SessionDep, auth: CurrentAuthDep
) -> EventOut:
    event = await service.add_event(session, proposal_id, body, ttl_days=await _ttl(session, auth))
    return EventOut.model_validate(event)
