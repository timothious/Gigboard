import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import ArchiveMixin, Base, IdMixin, TimestampMixin, VersionMixin


class Client(IdMixin, TimestampMixin, VersionMixin, ArchiveMixin, Base):
    __tablename__ = "clients"

    name: Mapped[str] = mapped_column(String(160))
    company: Mapped[str | None] = mapped_column(String(160))
    country: Mapped[str | None] = mapped_column(String(2))
    timezone: Mapped[str | None] = mapped_column(String(64))
    website: Mapped[str | None] = mapped_column(Text)
    acquisition_platform_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platforms.id"))
    acquisition_note: Mapped[str | None] = mapped_column(Text)
    default_currency: Mapped[str | None] = mapped_column(ForeignKey("currencies.code"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))

    __table_args__ = (
        CheckConstraint("status IN ('active','inactive')", name="status"),
        CheckConstraint("country IS NULL OR country ~ '^[A-Z]{2}$'", name="country"),
        Index("ix_clients_archived_at", "archived_at"),
        Index("ix_clients_acquisition_platform_id", "acquisition_platform_id"),
        Index(
            "ix_clients_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}
        ),
        Index(
            "ix_clients_company_trgm",
            "company",
            postgresql_using="gin",
            postgresql_ops={"company": "gin_trgm_ops"},
        ),
    )


class Contact(IdMixin, TimestampMixin, Base):
    __tablename__ = "contacts"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"))
    full_name: Mapped[str] = mapped_column(String(160))
    role_title: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(CITEXT)
    phone: Mapped[str | None] = mapped_column(String(40))
    linkedin_url: Mapped[str | None] = mapped_column(Text)
    is_primary: Mapped[bool] = mapped_column(server_default=text("false"))

    __table_args__ = (
        Index("ix_contacts_client_id", "client_id"),
        Index("ix_contacts_email", "email"),
        # At most one primary contact per client.
        Index("uq_contacts_primary", "client_id", unique=True, postgresql_where=text("is_primary")),
    )
