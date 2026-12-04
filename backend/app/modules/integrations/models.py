import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

INTEGRATION_STATUSES = ("disconnected", "idle", "running", "failed", "needs_reauth")
EVENT_TYPES = (
    "new_enquiry",
    "proposal_viewed",
    "invite",
    "offer",
    "hired",
    "declined",
    "payment",
    "message",
    "unknown",
)
EVENT_STATUSES = ("new", "parsed", "pending_review", "accepted", "rejected", "ignored", "failed")
TARGET_TYPES = ("lead", "proposal", "payment")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Integration(IdMixin, TimestampMixin, Base):
    __tablename__ = "integrations"

    provider: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))
    is_enabled: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'disconnected'"))
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )  # nothing secret
    credentials_enc: Mapped[bytes | None] = mapped_column(
        LargeBinary
    )  # AES-GCM blob, never returned by the API
    cursor: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    auto_accept: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, server_default=text("30"))
    last_sync_at: Mapped[datetime | None]
    last_success_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    paused_until: Mapped[datetime | None]  # circuit breaker after repeated upstream failures

    __table_args__ = (
        CheckConstraint(_in("status", INTEGRATION_STATUSES), name="status"),
        CheckConstraint("sync_interval_minutes >= 5", name="sync_interval"),
        Index("uq_integrations_provider_name", "provider", "name", unique=True),
    )


class SyncLog(IdMixin, Base):
    __tablename__ = "sync_logs"

    integration_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"))
    trigger: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(server_default=text("now()"))
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(Text, server_default=text("'running'"))
    items_fetched: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    items_created: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    items_skipped: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    items_failed: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("trigger IN ('schedule', 'manual')", name="trigger"),
        CheckConstraint("status IN ('running', 'success', 'partial', 'failed')", name="status"),
        Index("ix_sync_logs_integration_started", "integration_id", text("started_at DESC")),
    )


class EmailEvent(IdMixin, Base):
    """A message seen by a mail integration. The body is only kept when the owner enables it (FR-132)."""

    __tablename__ = "email_events"

    integration_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"))
    provider_message_id: Mapped[str] = mapped_column(String(200))
    thread_id: Mapped[str | None] = mapped_column(String(200))
    received_at: Mapped[datetime]
    from_address: Mapped[str] = mapped_column(CITEXT)
    subject: Mapped[str] = mapped_column(String(500))
    snippet: Mapped[str | None] = mapped_column(Text)
    body_text: Mapped[str | None] = mapped_column(Text)
    event_type: Mapped[str] = mapped_column(Text, server_default=text("'unknown'"))
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("0"))
    parser_name: Mapped[str | None] = mapped_column(String(60))
    extracted: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    processing_status: Mapped[str] = mapped_column(Text, server_default=text("'new'"))
    error_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=text("now()"))

    __table_args__ = (
        CheckConstraint(_in("event_type", EVENT_TYPES), name="event_type"),
        CheckConstraint(_in("processing_status", EVENT_STATUSES), name="processing_status"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        Index("uq_email_events_message", "integration_id", "provider_message_id", unique=True),
        Index("ix_email_events_status", "processing_status"),
        Index("ix_email_events_received", text("received_at DESC")),
    )


class PendingRecord(IdMixin, TimestampMixin, Base):
    """The review inbox: a proposed change that alters nothing until the owner accepts it (BR-10)."""

    __tablename__ = "pending_records"

    integration_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integrations.id", ondelete="CASCADE"))
    email_event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("email_events.id", ondelete="CASCADE")
    )
    external_id: Mapped[str | None] = mapped_column(String(200))
    target_type: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    matched_entity_id: Mapped[uuid.UUID | None]
    match_candidates: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    proposed_data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    resolved_at: Mapped[datetime | None]
    resulting_entity_id: Mapped[uuid.UUID | None]

    __table_args__ = (
        CheckConstraint(_in("target_type", TARGET_TYPES), name="target_type"),
        CheckConstraint("action IN ('create', 'update')", name="action"),
        CheckConstraint("status IN ('pending', 'accepted', 'rejected', 'ignored')", name="status"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        Index(
            "uq_pending_records_open",
            "integration_id",
            "target_type",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL AND status = 'pending'"),
        ),
        Index("ix_pending_records_status", "status", "created_at"),
    )
