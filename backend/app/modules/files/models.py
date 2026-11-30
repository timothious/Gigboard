import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin
from app.modules.activity.models import entity_type_check


class Attachment(IdMixin, Base):
    """Metadata for a content-addressed file on the files volume (FR-150).

    storage_path is not unique: identical content uploaded twice shares one physical file."""

    __tablename__ = "attachments"

    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID]
    original_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    deleted_at: Mapped[datetime | None]

    __table_args__ = (
        CheckConstraint(entity_type_check("entity_type"), name="entity_type"),
        CheckConstraint("size_bytes > 0", name="size_bytes"),
        Index("ix_attachments_entity", "entity_type", "entity_id"),
        Index("ix_attachments_sha256", "sha256"),
    )
