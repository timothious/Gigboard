import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import ensure_exists
from app.core.errors import AppError, conflict, not_found, validation_error
from app.core.http import check_if_match, like_pattern, require_fields
from app.modules.activity import service as activity
from app.modules.clients import service as clients
from app.modules.clients.models import Client, Contact
from app.modules.leads.models import CLOSED_STATUSES, Lead
from app.modules.leads.schemas import ConvertIn, LeadCreate, LeadPatch
from app.modules.reference.models import Currency, Platform, ServiceCategory


async def get(session: AsyncSession, lead_id: uuid.UUID, *, lock: bool = False) -> Lead:
    stmt = select(Lead).where(Lead.id == lead_id)
    if lock:
        stmt = stmt.with_for_update(of=Lead)
    lead = (await session.execute(stmt)).scalar_one_or_none()
    if lead is None:
        raise not_found("Lead")
    return lead


def _flatten_value(data: dict[str, Any]) -> None:
    """API shape {potential_value: {amount, currency}} -> columns potential_value + currency."""
    if "potential_value" in data:
        money = data.pop("potential_value")
        data["potential_value"] = money["amount"] if money else None
        data["currency"] = money["currency"] if money else None


async def _check_refs(session: AsyncSession, data: dict[str, Any]) -> None:
    await ensure_exists(session, Platform, data.get("platform_id"), "platform_id")
    await ensure_exists(session, ServiceCategory, data.get("service_category_id"), "service_category_id")
    await ensure_exists(session, Currency, data.get("currency"), "potential_value.currency")


async def _raise_if_duplicate(session: AsyncSession, platform_id: uuid.UUID, external_id: str) -> None:
    existing = (
        await session.execute(
            select(Lead.id).where(Lead.platform_id == platform_id, Lead.external_id == external_id)
        )
    ).scalar_one_or_none()
    if existing:
        raise conflict(
            "duplicate",
            "A lead with this platform and external id exists.",
            [{"field": "external_id", "code": "duplicate", "existing_id": str(existing)}],
        )


async def create(session: AsyncSession, body: LeadCreate) -> Lead:
    data = body.model_dump()
    _flatten_value(data)
    await _check_refs(session, data)
    if data["external_id"]:
        await _raise_if_duplicate(session, data["platform_id"], data["external_id"])
    lead = Lead(**data)
    session.add(lead)
    await session.flush()
    await session.refresh(lead, ["platform"])
    activity.record(
        session, entity_type="lead", entity_id=lead.id, activity_type="created",
        summary=f"Lead created: {lead.title}",
    )  # fmt: skip
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "duplicate", "A lead with this platform and external id exists.") from exc
    return lead


def list_stmt(
    *,
    q: str | None,
    status: str | None,
    platform_id: uuid.UUID | None,
    client_id: uuid.UUID | None,
    follow_up_lte: Any,
    follow_up_gte: Any,
    value_gte: Any,
    value_lte: Any,
    overdue_before: Any,
    include_archived: bool,
) -> Any:
    stmt = select(Lead)
    if not include_archived:
        stmt = stmt.where(Lead.archived_at.is_(None))
    if status:
        stmt = stmt.where(Lead.status.in_(status.split(",")))
    if platform_id:
        stmt = stmt.where(Lead.platform_id == platform_id)
    if client_id:
        stmt = stmt.where(Lead.client_id == client_id)
    if follow_up_lte:
        stmt = stmt.where(Lead.follow_up_date <= follow_up_lte)
    if follow_up_gte:
        stmt = stmt.where(Lead.follow_up_date >= follow_up_gte)
    if value_gte is not None:
        stmt = stmt.where(Lead.potential_value >= value_gte)
    if value_lte is not None:
        stmt = stmt.where(Lead.potential_value <= value_lte)
    if overdue_before:
        stmt = stmt.where(Lead.follow_up_date < overdue_before, Lead.status.not_in(CLOSED_STATUSES))
    if q:
        pattern = like_pattern(q)
        stmt = stmt.where(
            Lead.title.ilike(pattern) | Lead.company.ilike(pattern) | Lead.contact_name.ilike(pattern)
        )
    return stmt


async def update(session: AsyncSession, lead: Lead, body: LeadPatch, if_match: str | None) -> Lead:
    check_if_match(if_match, lead.version)
    changes = body.model_dump(exclude_unset=True)
    require_fields(changes, "title", "status")
    _flatten_value(changes)
    await _check_refs(session, changes)
    new_status = changes.get("status")
    if new_status and new_status != lead.status:
        if lead.status == "won":
            raise conflict("invalid_transition", "A converted lead's status cannot be changed.")
        if new_status == "won":
            raise validation_error("status", "Use the convert action to win a lead.")
    old = activity.snapshot(lead, changes.keys())
    for key, value in changes.items():
        setattr(lead, key, value)
    diff = activity.diff(old, activity.snapshot(lead, changes.keys()))
    if diff:
        lead.touch()
        status_changed = "status" in diff
        activity.record(
            session, entity_type="lead", entity_id=lead.id,
            activity_type="status_changed" if status_changed else "updated",
            summary=(
                f"Lead status: {diff['status']['old']} → {diff['status']['new']}"
                if status_changed
                else f"Lead updated: {lead.title}"
            ),
            changes=diff, client_id=lead.client_id,
        )  # fmt: skip
    await session.commit()
    return lead


async def set_archived(session: AsyncSession, lead: Lead, archived: bool) -> Lead:
    if archived == (lead.archived_at is not None):
        return lead
    lead.archived_at = clock.now() if archived else None
    lead.touch()
    activity.record(
        session, entity_type="lead", entity_id=lead.id,
        activity_type="archived" if archived else "unarchived",
        summary=f"Lead {'archived' if archived else 'restored'}: {lead.title}", client_id=lead.client_id,
    )  # fmt: skip
    await session.commit()
    return lead


async def convert(
    session: AsyncSession, lead_id: uuid.UUID, body: ConvertIn
) -> tuple[Lead, Client, Contact | None, bool]:
    """FR-015 / BR-01: atomic and idempotent. Returns (lead, client, contact, created)."""
    lead = await get(session, lead_id, lock=True)
    if lead.client_id is not None:
        client = await clients.get(session, lead.client_id)
        contacts = await clients.list_contacts(session, client.id)
        return lead, client, next((c for c in contacts if c.is_primary), None), False

    client = clients.new_client(
        {
            "name": body.client_name or lead.company or lead.contact_name or lead.title,
            "company": lead.company,
            "acquisition_platform_id": lead.platform_id,
            "default_currency": lead.currency,
        }
    )
    session.add(client)
    await session.flush()
    clients.record_created(session, client, f"Client created from lead: {lead.title}")

    contact = None
    if body.copy_contact and lead.contact_name:
        contact = await clients.add_contact(
            session,
            client,
            {
                "full_name": lead.contact_name,
                "email": lead.contact_email,
                "phone": lead.contact_phone,
                "is_primary": True,
            },
            commit=False,
        )

    old_status = lead.status
    lead.status = "won"
    lead.client_id = client.id
    lead.converted_at = clock.now()
    lead.touch()
    activity.record(
        session,
        entity_type="lead",
        entity_id=lead.id,
        activity_type="status_changed",
        summary=f"Lead converted to client: {client.name}",
        changes={
            "status": {"old": old_status, "new": "won"},
            "client_id": {"old": None, "new": str(client.id)},
        },
        client_id=client.id,
    )
    await session.commit()
    return lead, client, contact, True


async def search(session: AsyncSession, q: str, limit: int) -> list[dict[str, Any]]:
    pattern = like_pattern(q)
    stmt = (
        select(Lead)
        .where(
            Lead.archived_at.is_(None),
            Lead.title.ilike(pattern) | Lead.company.ilike(pattern) | Lead.contact_name.ilike(pattern),
        )
        .order_by(Lead.updated_at.desc())
        .limit(limit)
    )
    return [
        {"type": "lead", "id": x.id, "title": x.title, "subtitle": x.company}
        for x in (await session.execute(stmt)).scalars()
    ]


async def calendar_items(session: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    stmt = select(Lead).where(
        Lead.archived_at.is_(None),
        Lead.status.not_in(CLOSED_STATUSES),
        Lead.follow_up_date.between(start, end),
    )
    return [
        {"type": "follow_up", "entity_type": "lead", "id": x.id, "title": f"Follow up: {x.title}",
         "date": x.follow_up_date, "status": x.status}
        for x in (await session.execute(stmt)).scalars()
    ]  # fmt: skip
