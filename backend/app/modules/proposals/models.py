import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import ArchiveMixin, Base, IdMixin, TimestampMixin, VersionMixin
from app.modules.proposals.transitions import STATUSES
from app.modules.reference.models import Platform

SOURCES = ("manual", "api", "email", "system")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Proposal(IdMixin, TimestampMixin, VersionMixin, ArchiveMixin, Base):
    __tablename__ = "proposals"

    platform_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("platforms.id"))
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clients.id"))
    lead_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("leads.id"))
    service_category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_categories.id"))
    job_title: Mapped[str] = mapped_column(String(300))
    job_description: Mapped[str | None] = mapped_column(Text)
    job_url: Mapped[str | None] = mapped_column(Text)
    pricing_type: Mapped[str] = mapped_column(Text, server_default=text("'fixed'"))
    proposed_amount: Mapped[Decimal | None]
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    connects_used: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(Text, server_default=text("'draft'"))
    status_source: Mapped[str] = mapped_column(Text, server_default=text("'manual'"))
    submitted_at: Mapped[datetime | None]
    status_changed_at: Mapped[datetime]
    expires_at: Mapped[datetime | None]
    closed_reason: Mapped[str | None] = mapped_column(Text)
    current_version: Mapped[int] = mapped_column(server_default=text("1"))
    external_id: Mapped[str | None] = mapped_column(String(200))
    external_url: Mapped[str | None] = mapped_column(Text)

    platform: Mapped[Platform] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="status"),
        CheckConstraint(_in("status_source", SOURCES), name="status_source"),
        CheckConstraint("pricing_type IN ('fixed','hourly')", name="pricing_type"),
        CheckConstraint("proposed_amount IS NULL OR proposed_amount >= 0", name="proposed_amount"),
        CheckConstraint("hourly_rate IS NULL OR hourly_rate >= 0", name="hourly_rate"),
        CheckConstraint("connects_used IS NULL OR connects_used >= 0", name="connects_used"),
        CheckConstraint("pricing_type <> 'hourly' OR hourly_rate IS NOT NULL", name="hourly_has_rate"),
        CheckConstraint("status = 'draft' OR submitted_at IS NOT NULL", name="submitted_has_date"),
        Index(
            "uq_proposals_platform_external",
            "platform_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index("ix_proposals_status_submitted_at", "status", text("submitted_at DESC")),
        Index("ix_proposals_client_id", "client_id"),
        Index("ix_proposals_lead_id", "lead_id"),
        Index("ix_proposals_platform_id_status", "platform_id", "status"),
        Index("ix_proposals_submitted_at", "submitted_at"),
        Index(
            "ix_proposals_expires_at", "expires_at", postgresql_where=text("status IN ('submitted','viewed')")
        ),
        Index(
            "ix_proposals_title_trgm",
            "job_title",
            postgresql_using="gin",
            postgresql_ops={"job_title": "gin_trgm_ops"},
        ),
    )


class ProposalVersion(IdMixin, Base):
    """Immutable cover-letter snapshot (FR-031, BR-26). A trigger blocks edits to its content."""

    __tablename__ = "proposal_versions"

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"))
    version_no: Mapped[int]
    cover_letter: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal | None]
    currency: Mapped[str | None] = mapped_column(String(3))
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    change_note: Mapped[str | None] = mapped_column(Text)
    submitted: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        UniqueConstraint("proposal_id", "version_no"),
        CheckConstraint("version_no >= 1", name="version_no"),
    )


class ProposalEvent(IdMixin, Base):
    """Append-only history of status changes, interviews and negotiations (FR-033)."""

    __tablename__ = "proposal_events"

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(Text)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime]
    amount: Mapped[Decimal | None]
    currency: Mapped[str | None] = mapped_column(String(3))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            _in("event_type", ("status_change", "interview", "negotiation", "message", "note", "reopened")),
            name="event_type",
        ),
        CheckConstraint(_in("source", SOURCES), name="source"),
        Index("ix_proposal_events_proposal_id_occurred_at", "proposal_id", "occurred_at"),
        Index("ix_proposal_events_event_type", "event_type"),
    )
