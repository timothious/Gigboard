import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin

ENTITY_TYPES = (
    "lead", "client", "contact", "proposal", "project", "milestone", "task", "time_entry",
    "invoice", "payment", "expense", "integration", "email_event", "setting", "note", "attachment",
    "reminder",
)  # fmt: skip


def entity_type_check(column: str) -> str:
    return f"{column} IN ({', '.join(repr(t) for t in ENTITY_TYPES)})"


class Activity(IdMixin, Base):
    """Append-only timeline row (FR-110..116). UPDATE/DELETE are blocked by a trigger."""

    __tablename__ = "activities"

    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID]
    activity_type: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(String(300))
    changes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    actor: Mapped[str] = mapped_column(String(80), server_default=text("'user'"))
    client_id: Mapped[uuid.UUID | None]
    project_id: Mapped[uuid.UUID | None]

    __table_args__ = (
        CheckConstraint(entity_type_check("entity_type"), name="entity_type"),
        Index("ix_activities_occurred_at_id", text("occurred_at DESC"), text("id DESC")),
        Index("ix_activities_entity", "entity_type", "entity_id", text("occurred_at DESC")),
        Index("ix_activities_client", "client_id", text("occurred_at DESC")),
        Index("ix_activities_project", "project_id", text("occurred_at DESC")),
        Index("ix_activities_activity_type", "activity_type"),
    )


class Note(IdMixin, Base):
    """Markdown note on any entity (FR-153, FR-024). Soft-deleted; edits keep the prior body."""

    __tablename__ = "notes"

    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID]
    note_type: Mapped[str] = mapped_column(Text, server_default=text("'note'"))
    body: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    is_pinned: Mapped[bool] = mapped_column(server_default=text("false"))
    edit_count: Mapped[int] = mapped_column(server_default=text("0"))
    previous_body: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint(entity_type_check("entity_type"), name="entity_type"),
        CheckConstraint("note_type IN ('note','call','email','meeting','message')", name="note_type"),
        Index("ix_notes_entity", "entity_type", "entity_id", text("occurred_at DESC")),
    )
