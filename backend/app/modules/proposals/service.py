import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import AppError, conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.clients.models import Client
from app.modules.leads.models import Lead
from app.modules.proposals import transitions
from app.modules.proposals.models import Proposal, ProposalEvent, ProposalVersion
from app.modules.proposals.schemas import (
    EventCreate,
    ProposalCreate,
    ProposalPatch,
    ReopenIn,
    StatusIn,
    VersionCreate,
)
from app.modules.reference.models import Currency, Platform, ServiceCategory


async def get(session: AsyncSession, proposal_id: uuid.UUID, *, lock: bool = False) -> Proposal:
    stmt = select(Proposal).where(Proposal.id == proposal_id)
    if lock:
        stmt = stmt.with_for_update(of=Proposal)
    proposal = (await session.execute(stmt)).scalar_one_or_none()
    if proposal is None:
        raise not_found("Proposal")
    return proposal


def _apply_money(data: dict[str, Any]) -> None:
    """Folds proposed_amount {amount, currency} into the proposed_amount and currency columns."""
    money = data.get("proposed_amount")
    if money is not None:
        if data.get("currency") not in (None, money["currency"]):
            raise validation_error("currency", "Does not match proposed_amount.currency.")
        data["proposed_amount"] = money["amount"]
        data["currency"] = money["currency"]
    elif data.get("currency") is None:
        data.pop("currency", None)


async def _check_refs(session: AsyncSession, data: dict[str, Any]) -> None:
    await ensure_exists(session, Platform, data.get("platform_id"), "platform_id")
    await ensure_exists(session, Client, data.get("client_id"), "client_id")
    await ensure_exists(session, Lead, data.get("lead_id"), "lead_id")
    await ensure_exists(session, ServiceCategory, data.get("service_category_id"), "service_category_id")
    await ensure_exists(session, Currency, data.get("currency"), "currency")


def _validate_pricing(p: Proposal) -> None:
    if p.pricing_type == "hourly" and p.hourly_rate is None:
        raise validation_error("hourly_rate", "Required when pricing_type is hourly.")


def _set_expiry(p: Proposal, base: datetime, ttl_days: int) -> None:
    """Only open proposals that await a response can auto-expire (AC-PRO-04)."""
    p.expires_at = base + timedelta(days=ttl_days) if p.status in ("submitted", "viewed") else None


def _actor(source: str) -> str:
    return "system" if source == "system" else "user"


def _event(p: Proposal, event_type: str, source: str, occurred_at: datetime, **fields: Any) -> ProposalEvent:
    return ProposalEvent(
        proposal_id=p.id, event_type=event_type, source=source, occurred_at=occurred_at, **fields
    )


async def create(
    session: AsyncSession, body: ProposalCreate, *, base_currency: str, ttl_days: int
) -> Proposal:
    data = body.model_dump(exclude={"cover_letter", "status", "submitted_at"})
    _apply_money(data)
    data.setdefault("currency", base_currency)
    await _check_refs(session, data)
    if body.status == "draft" and body.submitted_at is not None:
        raise validation_error("submitted_at", "A draft cannot have a submitted date.")
    if data["external_id"]:
        await _raise_if_duplicate(session, data["platform_id"], data["external_id"])

    now = clock.now()
    submitted = body.status == "submitted"
    proposal = Proposal(
        **data,
        status=body.status,
        submitted_at=(body.submitted_at or now) if submitted else None,
        status_changed_at=body.submitted_at or now,
    )
    _validate_pricing(proposal)
    if submitted:
        _set_expiry(proposal, proposal.submitted_at or now, ttl_days)
    session.add(proposal)
    await session.flush()
    session.add(
        ProposalVersion(
            proposal_id=proposal.id, version_no=1, cover_letter=body.cover_letter,
            amount=proposal.proposed_amount, currency=proposal.currency,
            hourly_rate=proposal.hourly_rate, submitted=submitted,
        )
    )  # fmt: skip
    if submitted:
        session.add(
            _event(proposal, "status_change", "manual", proposal.status_changed_at, to_status="submitted")
        )
    await session.refresh(proposal, ["platform"])
    activity.record(
        session, entity_type="proposal", entity_id=proposal.id, activity_type="created",
        summary=f"Proposal created: {proposal.job_title}", client_id=proposal.client_id,
    )  # fmt: skip
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "duplicate", "A proposal with this platform and external id exists.") from exc
    return proposal


async def _raise_if_duplicate(session: AsyncSession, platform_id: uuid.UUID, external_id: str) -> None:
    existing = (
        await session.execute(
            select(Proposal.id).where(
                Proposal.platform_id == platform_id, Proposal.external_id == external_id
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise conflict(
            "duplicate",
            "A proposal with this platform and external id exists.",
            [{"field": "external_id", "code": "duplicate", "existing_id": str(existing)}],
        )


def list_stmt(
    *,
    q: str | None,
    statuses: list[str] | None,
    platform_id: uuid.UUID | None,
    client_id: uuid.UUID | None,
    lead_id: uuid.UUID | None,
    service_category_id: uuid.UUID | None,
    submitted_gte: datetime | None,
    submitted_lte: datetime | None,
    amount_gte: Decimal | None,
    amount_lte: Decimal | None,
    include_archived: bool,
) -> Any:
    stmt = select(Proposal)
    if not include_archived:
        stmt = stmt.where(Proposal.archived_at.is_(None))
    if statuses:
        stmt = stmt.where(Proposal.status.in_(statuses))
    for column, value in (
        (Proposal.platform_id, platform_id),
        (Proposal.client_id, client_id),
        (Proposal.lead_id, lead_id),
        (Proposal.service_category_id, service_category_id),
    ):
        if value:
            stmt = stmt.where(column == value)
    if submitted_gte:
        stmt = stmt.where(Proposal.submitted_at >= submitted_gte)
    if submitted_lte:
        stmt = stmt.where(Proposal.submitted_at <= submitted_lte)
    if amount_gte is not None:
        stmt = stmt.where(Proposal.proposed_amount >= amount_gte)
    if amount_lte is not None:
        stmt = stmt.where(Proposal.proposed_amount <= amount_lte)
    if q:
        pattern = like_pattern(q)
        cover_letter_match = exists().where(
            and_(
                ProposalVersion.proposal_id == Proposal.id,
                ProposalVersion.version_no == Proposal.current_version,
                ProposalVersion.cover_letter.ilike(pattern),
            )
        )
        stmt = stmt.where(
            Proposal.job_title.ilike(pattern) | Proposal.job_description.ilike(pattern) | cover_letter_match
        )
    return stmt


async def update(
    session: AsyncSession, proposal: Proposal, body: ProposalPatch, if_match: str | None
) -> Proposal:
    check_if_match(if_match, proposal.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "job_title", "pricing_type")
    _apply_money(changes)
    await _check_refs(session, changes)
    old = activity.snapshot(proposal, changes.keys())
    for key, value in changes.items():
        setattr(proposal, key, value)
    _validate_pricing(proposal)
    diff = activity.diff(old, activity.snapshot(proposal, changes.keys()))
    if diff:
        proposal.touch()
        activity.record(
            session, entity_type="proposal", entity_id=proposal.id, activity_type="updated",
            summary=f"Proposal updated: {proposal.job_title}", changes=diff, client_id=proposal.client_id,
        )  # fmt: skip
    await session.commit()
    return proposal


async def set_archived(session: AsyncSession, proposal: Proposal, archived: bool) -> Proposal:
    if archived == (proposal.archived_at is not None):
        return proposal
    proposal.archived_at = clock.now() if archived else None
    proposal.touch()
    activity.record(
        session, entity_type="proposal", entity_id=proposal.id,
        activity_type="archived" if archived else "unarchived",
        summary=f"Proposal {'archived' if archived else 'restored'}: {proposal.job_title}",
        client_id=proposal.client_id,
    )  # fmt: skip
    await session.commit()
    return proposal


# --- versions ------------------------------------------------------------------------------


async def list_versions(session: AsyncSession, proposal_id: uuid.UUID) -> list[ProposalVersion]:
    stmt = (
        select(ProposalVersion)
        .where(ProposalVersion.proposal_id == proposal_id)
        .order_by(ProposalVersion.version_no.desc())
    )
    return list((await session.execute(stmt)).scalars())


async def get_version(session: AsyncSession, proposal_id: uuid.UUID, version_no: int) -> ProposalVersion:
    stmt = select(ProposalVersion).where(
        ProposalVersion.proposal_id == proposal_id, ProposalVersion.version_no == version_no
    )
    version = (await session.execute(stmt)).scalar_one_or_none()
    if version is None:
        raise not_found("Proposal version")
    return version


async def add_version(session: AsyncSession, proposal_id: uuid.UUID, body: VersionCreate) -> ProposalVersion:
    """FR-031: never edits an earlier version; pricing in the new version becomes current."""
    proposal = await get(session, proposal_id, lock=True)
    changes: dict[str, Any] = {}
    if body.amount is not None:
        changes["proposed_amount"] = {"amount": body.amount.amount, "currency": body.amount.currency}
        _apply_money(changes)
    if body.hourly_rate is not None:
        changes["hourly_rate"] = body.hourly_rate
    await _check_refs(session, changes)
    old = activity.snapshot(proposal, changes.keys())
    for key, value in changes.items():
        setattr(proposal, key, value)
    version = ProposalVersion(
        proposal_id=proposal.id,
        version_no=proposal.current_version + 1,
        cover_letter=body.cover_letter,
        amount=proposal.proposed_amount,
        currency=proposal.currency,
        hourly_rate=proposal.hourly_rate,
        change_note=body.change_note,
        submitted=proposal.status != "draft",
    )
    session.add(version)
    proposal.current_version = version.version_no
    proposal.touch()
    activity.record(
        session, entity_type="proposal", entity_id=proposal.id, activity_type="version_added",
        summary=f"Proposal version {version.version_no} added: {proposal.job_title}",
        changes={
            "current_version": {"old": version.version_no - 1, "new": version.version_no},
            **activity.diff(old, activity.snapshot(proposal, changes.keys())),
        },
        client_id=proposal.client_id,
    )  # fmt: skip
    await session.commit()
    return version


# --- status workflow -------------------------------------------------------------------------


def _record_status_activity(
    session: AsyncSession, p: Proposal, old: str, source: str, activity_type: str, summary: str
) -> None:
    activity.record(
        session, entity_type="proposal", entity_id=p.id, activity_type=activity_type,
        summary=f"{summary}: {p.job_title}", changes={"status": {"old": old, "new": p.status}},
        actor=_actor(source), client_id=p.client_id,
    )  # fmt: skip


async def _apply_transition(
    session: AsyncSession,
    p: Proposal,
    to_status: str,
    *,
    source: str,
    occurred_at: datetime,
    ttl_days: int,
    notes: str | None = None,
    amount: Any = None,
    reason: str | None = None,
) -> ProposalEvent:
    old = p.status
    p.status = to_status
    p.status_source = source
    p.status_changed_at = occurred_at
    if old == "draft":
        p.submitted_at = occurred_at
        current = await get_version(session, p.id, p.current_version)
        current.submitted = True
    if to_status in ("rejected", "withdrawn"):
        p.closed_reason = reason
    _set_expiry(p, occurred_at, ttl_days)
    p.touch()
    event = _event(
        p, "status_change", source, occurred_at, from_status=old, to_status=to_status, notes=notes,
        amount=amount.amount if amount else None, currency=amount.currency if amount else None,
    )  # fmt: skip
    session.add(event)
    _record_status_activity(session, p, old, source, "status_changed", f"Proposal {old} → {to_status}")
    return event


async def transition(
    session: AsyncSession, proposal_id: uuid.UUID, body: StatusIn, *, ttl_days: int, source: str | None = None
) -> tuple[Proposal, ProposalEvent]:
    """source overrides the request's 'manual' for changes applied from the review inbox."""
    proposal = await get(session, proposal_id, lock=True)
    if not transitions.can_transition(proposal.status, body.to_status):
        allowed = sorted(transitions.ALLOWED.get(proposal.status, frozenset()))
        raise conflict(
            "invalid_transition",
            f"Cannot move from '{proposal.status}' to '{body.to_status}'.",
            [{"from": proposal.status, "to": body.to_status, "allowed": allowed}],
        )
    event = await _apply_transition(
        session, proposal, body.to_status, source=source or body.source,
        occurred_at=body.occurred_at or clock.now(), ttl_days=ttl_days,
        notes=body.notes, amount=body.amount, reason=body.reason,
    )  # fmt: skip
    await session.commit()
    return proposal, event


async def reopen(session: AsyncSession, proposal_id: uuid.UUID, body: ReopenIn, *, ttl_days: int) -> Proposal:
    proposal = await get(session, proposal_id, lock=True)
    if not transitions.can_reopen(proposal.status, body.to_status):
        raise conflict(
            "invalid_transition", f"A '{proposal.status}' proposal cannot be reopened to '{body.to_status}'."
        )
    old = proposal.status
    now = clock.now()
    proposal.status = body.to_status
    proposal.status_source = "manual"
    proposal.status_changed_at = now
    proposal.closed_reason = None
    _set_expiry(proposal, now, ttl_days)
    proposal.touch()
    session.add(
        _event(
            proposal, "reopened", "manual", now, from_status=old, to_status=body.to_status, notes=body.notes
        )
    )
    _record_status_activity(
        session, proposal, old, "manual", "reopened", f"Proposal reopened ({old} → {body.to_status})"
    )
    await session.commit()
    return proposal


async def expire_stale(session: AsyncSession) -> int:
    """FR-039 / AC-PRO-04: submitted or viewed proposals past expires_at become expired (system)."""
    now = clock.now()
    stmt = (
        select(Proposal)
        .where(Proposal.status.in_(("submitted", "viewed")), Proposal.expires_at < now)
        .with_for_update(skip_locked=True, of=Proposal)
    )
    stale = list((await session.execute(stmt)).scalars())
    for proposal in stale:
        await _apply_transition(
            session, proposal, "expired", source="system", occurred_at=now, ttl_days=0,
            notes="No response within the expiry window.",
        )  # fmt: skip
    await session.commit()
    return len(stale)


# --- events --------------------------------------------------------------------------------


async def list_events(
    session: AsyncSession, proposal_id: uuid.UUID, limit: int | None = None
) -> list[ProposalEvent]:
    stmt = (
        select(ProposalEvent)
        .where(ProposalEvent.proposal_id == proposal_id)
        .order_by(ProposalEvent.occurred_at.desc(), ProposalEvent.created_at.desc())
    )
    if limit:
        stmt = stmt.limit(limit)
    return list((await session.execute(stmt)).scalars())


async def add_event(
    session: AsyncSession, proposal_id: uuid.UUID, body: EventCreate, *, ttl_days: int
) -> ProposalEvent:
    proposal = await get(session, proposal_id, lock=True)
    if proposal.status == "draft":
        raise conflict("invalid_transition", "Submit the proposal before recording events.")
    occurred_at = body.occurred_at or clock.now()
    event = _event(
        proposal, body.event_type, "manual", occurred_at, notes=body.notes, details=body.details,
        amount=body.amount.amount if body.amount else None,
        currency=body.amount.currency if body.amount else None,
    )  # fmt: skip
    session.add(event)
    _set_expiry(proposal, occurred_at, ttl_days)  # new activity restarts the expiry clock
    proposal.touch()
    activity.record(
        session, entity_type="proposal", entity_id=proposal.id, activity_type=f"{body.event_type}_recorded",
        summary=f"Proposal {body.event_type} recorded: {proposal.job_title}", client_id=proposal.client_id,
    )  # fmt: skip
    await session.commit()
    return event


async def duplicate(session: AsyncSession, proposal_id: uuid.UUID) -> Proposal:
    """FR-041: a new draft with copied fields and no external identity."""
    source = await get(session, proposal_id)
    current = await get_version(session, source.id, source.current_version)
    now = clock.now()
    copy = Proposal(
        platform_id=source.platform_id, client_id=source.client_id, lead_id=source.lead_id,
        service_category_id=source.service_category_id, job_title=source.job_title,
        job_description=source.job_description, job_url=source.job_url,
        pricing_type=source.pricing_type, proposed_amount=source.proposed_amount,
        hourly_rate=source.hourly_rate, currency=source.currency,
        connects_used=source.connects_used, status="draft", status_changed_at=now,
    )  # fmt: skip
    session.add(copy)
    await session.flush()
    session.add(
        ProposalVersion(
            proposal_id=copy.id, version_no=1, cover_letter=current.cover_letter, amount=copy.proposed_amount,
            currency=copy.currency, hourly_rate=copy.hourly_rate,
        )
    )  # fmt: skip
    await session.refresh(copy, ["platform"])
    activity.record(
        session,
        entity_type="proposal",
        entity_id=copy.id,
        activity_type="created",
        summary=f"Proposal duplicated: {copy.job_title}",
        changes={"duplicated_from": {"old": None, "new": str(source.id)}},
        client_id=copy.client_id,
    )
    await session.commit()
    return copy


# --- analytics and search --------------------------------------------------------------------


async def conversion(
    session: AsyncSession,
    *,
    group_by: str,
    tz: str,
    date_from: date | None,
    date_to: date | None,
) -> list[dict[str, Any]]:
    """FR-038 / FR-102. A proposal 'reached' a stage if its status or any status_change event did.
    Stages are cumulative: viewed counts anything at least as far as viewed."""
    event_rank = case(
        (ProposalEvent.to_status == "viewed", 1),
        (ProposalEvent.to_status == "interviewing", 2),
        (ProposalEvent.to_status == "negotiating", 3),
        (ProposalEvent.to_status == "accepted", 4),
        else_=0,
    )
    reached = (
        select(ProposalEvent.proposal_id, func.max(event_rank).label("rank"))
        .where(ProposalEvent.event_type.in_(("status_change", "reopened")))
        .group_by(ProposalEvent.proposal_id)
        .subquery()
    )
    status_rank = case(
        (Proposal.status == "viewed", 1),
        (Proposal.status == "interviewing", 2),
        (Proposal.status == "negotiating", 3),
        (Proposal.status == "accepted", 4),
        else_=0,
    )
    rank = func.greatest(func.coalesce(reached.c.rank, 0), status_rank)

    stmt: Any = (
        select(Proposal.id).select_from(Proposal).outerjoin(reached, reached.c.proposal_id == Proposal.id)
    )
    key: Any
    if group_by == "platform":
        key = Platform.code
        stmt = stmt.join(Platform, Platform.id == Proposal.platform_id)
    elif group_by == "category":
        key = func.coalesce(ServiceCategory.name, "uncategorized")
        stmt = stmt.outerjoin(ServiceCategory, ServiceCategory.id == Proposal.service_category_id)
    else:
        key = func.to_char(func.timezone(tz, Proposal.submitted_at), "YYYY-MM")

    stmt = (
        stmt.with_only_columns(
            key.label("key"),
            func.count().label("submitted"),
            func.count().filter(rank >= 1).label("viewed"),
            func.count().filter(rank >= 2).label("interviewing"),
            func.count().filter(rank == 4).label("accepted"),
        )
        .where(Proposal.submitted_at.is_not(None))
        .group_by(key)
        .order_by(key)
    )
    if date_from:
        stmt = stmt.where(func.timezone(tz, Proposal.submitted_at) >= date_from)
    if date_to:
        stmt = stmt.where(func.timezone(tz, Proposal.submitted_at) < date_to + timedelta(days=1))
    return [dict(r._mapping) for r in (await session.execute(stmt)).all()]


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    stmt = (
        select(Proposal)
        .where(Proposal.archived_at.is_(None), Proposal.job_title.ilike(like_pattern(q)))
        .order_by(Proposal.updated_at.desc())
        .limit(limit)
    )
    return [
        {"type": "proposal", "id": p.id, "title": p.job_title, "subtitle": p.status}
        for p in (await session.execute(stmt)).scalars()
    ]


async def calendar_items(session: AsyncSession, start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Interviews recorded as events; their date is resolved in the owner's timezone by the caller."""
    stmt = (
        select(ProposalEvent, Proposal.job_title, Proposal.status)
        .join(Proposal, Proposal.id == ProposalEvent.proposal_id)
        .where(
            ProposalEvent.event_type == "interview",
            ProposalEvent.occurred_at >= start,
            ProposalEvent.occurred_at < end,
            Proposal.archived_at.is_(None),
        )
    )
    return [
        {"type": "interview", "entity_type": "proposal", "id": e.proposal_id, "title": f"Interview: {title}",
         "date": e.occurred_at.date(), "starts_at": e.occurred_at, "status": status}
        for e, title, status in (await session.execute(stmt)).all()
    ]  # fmt: skip
