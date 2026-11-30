import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import ArchiveMixin, Base, IdMixin, TimestampMixin, VersionMixin
from app.modules.reference.models import Platform

LEAD_STATUSES = ("new", "contacted", "qualified", "proposal_sent", "negotiating", "won", "lost")
CLOSED_STATUSES = ("won", "lost")


class Lead(IdMixin, TimestampMixin, VersionMixin, ArchiveMixin, Base):
    __tablename__ = "leads"

    title: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str | None] = mapped_column(String(160))
    contact_email: Mapped[str | None] = mapped_column(CITEXT)
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    company: Mapped[str | None] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)
    platform_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("platforms.id"))
    external_id: Mapped[str | None] = mapped_column(String(200))
    external_url: Mapped[str | None] = mapped_column(Text)
    service_category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_categories.id"))
    potential_value: Mapped[Decimal | None]
    currency: Mapped[str | None] = mapped_column(ForeignKey("currencies.code"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'new'"))
    lost_reason: Mapped[str | None] = mapped_column(Text)
    follow_up_date: Mapped[date | None]
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clients.id"))
    converted_at: Mapped[datetime | None]

    platform: Mapped[Platform] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in LEAD_STATUSES)})", name="status"),
        CheckConstraint("potential_value IS NULL OR potential_value >= 0", name="potential_value"),
        CheckConstraint("potential_value IS NULL OR currency IS NOT NULL", name="value_has_currency"),
        Index(
            "uq_leads_platform_external",
            "platform_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index("ix_leads_status", "status", postgresql_where=text("archived_at IS NULL")),
        Index(
            "ix_leads_follow_up_date",
            "follow_up_date",
            postgresql_where=text("archived_at IS NULL AND status NOT IN ('won','lost')"),
        ),
        Index("ix_leads_platform_id", "platform_id"),
        Index("ix_leads_client_id", "client_id"),
        Index(
            "ix_leads_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}
        ),
        Index(
            "ix_leads_company_trgm",
            "company",
            postgresql_using="gin",
            postgresql_ops={"company": "gin_trgm_ops"},
        ),
    )
