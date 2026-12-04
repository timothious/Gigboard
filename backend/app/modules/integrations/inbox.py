"""The review inbox (FR-122, BR-10): events become pending records, and only an explicit accept (or a
per-integration auto-accept for high-confidence events) changes business data."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import AppError, conflict, not_found, validation_error
from app.core.http import Money
from app.modules.finance import payments as payments_service
from app.modules.finance.schemas import PaymentCreate
from app.modules.integrations import matching
from app.modules.integrations.models import EmailEvent, Integration, PendingRecord
from app.modules.integrations.parsers import Parsed
from app.modules.leads import service as leads_service
from app.modules.leads.models import Lead
from app.modules.leads.schemas import LeadCreate
from app.modules.proposals import service as proposals_service
from app.modules.proposals.schemas import StatusIn
from app.modules.reference.models import Platform

STATUS_FOR_EVENT = {
    "proposal_viewed": "viewed",
    "invite": "interviewing",
    "offer": "negotiating",
    "hired": "accepted",
    "declined": "rejected",
}


async def create_pending(
    session: AsyncSession, integration: Integration, event: EmailEvent, parsed: Parsed
) -> PendingRecord | None:
    """The proposed change for a classified event, or None for events that carry no change."""
    if parsed.platform is None or parsed.event_type in ("message", "unknown"):
        return None
    platform = (
        await session.execute(select(Platform).where(Platform.code == parsed.platform))
    ).scalar_one_or_none()
    if platform is None:
        return None
    x = parsed.extracted
    base = {"platform": parsed.platform, "external_id": x.get("external_id"), "external_url": x.get("url")}
    record = PendingRecord(
        integration_id=integration.id,
        email_event_id=event.id,
        external_id=x.get("external_id"),
        confidence=parsed.confidence,
        target_type="proposal",
        action="update",
    )
    if parsed.event_type == "new_enquiry":
        record.target_type, record.action = "lead", "create"
        record.proposed_data = {
            **base,
            "title": x.get("job_title") or event.subject,
            "description": event.snippet,
            "company": x.get("client_name"),
        }
    elif parsed.event_type == "payment":
        record.target_type, record.action = "payment", "create"
        record.proposed_data = {
            **base,
            "amount": x.get("amount"),
            "currency": x.get("currency"),
            "received_date": event.received_at.date().isoformat(),
        }
    else:
        found = await matching.candidates(session, platform.id, x)
        record.match_candidates = found
        if found and found[0]["score"] >= matching.THRESHOLD:
            record.matched_entity_id = uuid.UUID(found[0]["id"])
        record.proposed_data = {
            **base,
            "to_status": STATUS_FOR_EVENT[parsed.event_type],
            "occurred_at": event.received_at.isoformat(),
            "notes": f"From email: {event.subject}",
        }
    session.add(record)
    await session.flush()
    return record


async def _platform_id(session: AsyncSession, code: str) -> uuid.UUID:
    platform = (await session.execute(select(Platform).where(Platform.code == code))).scalar_one_or_none()
    if platform is None:
        raise validation_error("platform", "Unknown platform.")
    return platform.id


async def _apply_lead(session: AsyncSession, data: dict[str, Any]) -> uuid.UUID:
    platform_id = await _platform_id(session, data["platform"])
    body = LeadCreate(
        title=data["title"][:200],
        platform_id=platform_id,
        external_id=data.get("external_id"),
        external_url=data.get("external_url"),
        description=data.get("description"),
        company=data.get("company"),
    )
    try:
        return (await leads_service.create(session, body)).id
    except AppError as exc:
        if exc.code != "duplicate" or not data.get("external_id"):
            raise
        stmt = select(Lead.id).where(Lead.platform_id == platform_id, Lead.external_id == data["external_id"])
        return (await session.execute(stmt)).scalar_one()  # already imported: accepting again is a no-op


async def _apply_proposal(
    session: AsyncSession,
    record: PendingRecord,
    data: dict[str, Any],
    link_to: uuid.UUID | None,
    ttl_days: int,
) -> uuid.UUID:
    proposal_id = link_to or record.matched_entity_id
    if proposal_id is None:
        raise validation_error("link_to_id", "Choose the proposal this email refers to.")
    proposal = await proposals_service.get(session, proposal_id)
    if proposal.status != data["to_status"]:
        body = StatusIn(
            to_status=data["to_status"], occurred_at=data.get("occurred_at"), notes=data.get("notes")
        )
        await proposals_service.transition(session, proposal_id, body, ttl_days=ttl_days, source="email")
    return proposal_id


async def _apply_payment(session: AsyncSession, data: dict[str, Any], base_currency: str) -> uuid.UUID:
    if not (data.get("amount") and data.get("currency")):
        raise validation_error("amount", "The email has no amount. Enter it before accepting.")
    if not any(data.get(k) for k in ("client_id", "project_id", "invoice_id")):
        raise validation_error("project_id", "Choose the project, invoice or client this payment belongs to.")
    body = PaymentCreate(
        amount=Money(amount=Decimal(data["amount"]), currency=data["currency"]),
        received_date=date.fromisoformat(data["received_date"]),
        platform_id=await _platform_id(session, data["platform"]),
        external_id=data.get("external_id"),
        client_id=data.get("client_id"),
        project_id=data.get("project_id"),
        invoice_id=data.get("invoice_id"),
        fx_rate_to_base=data.get("fx_rate_to_base"),
    )
    return (await payments_service.create(session, body, base_currency=base_currency)).id


async def get(session: AsyncSession, record_id: uuid.UUID) -> PendingRecord:
    record = await session.get(PendingRecord, record_id)
    if record is None:
        raise not_found("Pending record")
    return record


async def _resolve(
    session: AsyncSession, record: PendingRecord, status: str, entity_id: uuid.UUID | None
) -> None:
    record.status, record.resolved_at, record.resulting_entity_id = status, clock.now(), entity_id
    event = await session.get(EmailEvent, record.email_event_id) if record.email_event_id else None
    if event is not None:
        event.processing_status = {"accepted": "accepted", "rejected": "rejected", "ignored": "ignored"}[
            status
        ]
    await session.commit()


async def accept(
    session: AsyncSession,
    record: PendingRecord,
    *,
    overrides: dict[str, Any],
    link_to_id: uuid.UUID | None,
    ttl_days: int,
    base_currency: str,
) -> PendingRecord:
    """Applies the change through the normal services. Accepting twice is a no-op (AC-INT-05)."""
    if record.status == "accepted":
        return record
    if record.status != "pending":
        raise conflict("invalid_state", f"This record was already {record.status}.")
    data = {**record.proposed_data, **overrides}
    if record.target_type == "lead":
        entity_id = await _apply_lead(session, data)
    elif record.target_type == "proposal":
        entity_id = await _apply_proposal(session, record, data, link_to_id, ttl_days)
    else:
        entity_id = await _apply_payment(session, data, base_currency)
    await _resolve(session, record, "accepted", entity_id)
    return record


async def dismiss(session: AsyncSession, record: PendingRecord, status: str) -> PendingRecord:
    """Reject or ignore: business data is untouched."""
    if record.status == status:
        return record
    if record.status != "pending":
        raise conflict("invalid_state", f"This record was already {record.status}.")
    await _resolve(session, record, status, None)
    return record


def list_stmt(
    *, status: str | None, target_type: str | None, integration_id: uuid.UUID | None
) -> Select[Any]:
    stmt = select(PendingRecord, EmailEvent).outerjoin(
        EmailEvent, EmailEvent.id == PendingRecord.email_event_id
    )
    for column, value in (
        (PendingRecord.status, status),
        (PendingRecord.target_type, target_type),
        (PendingRecord.integration_id, integration_id),
    ):
        if value:
            stmt = stmt.where(column == value)
    return cast(Select[Any], stmt)
