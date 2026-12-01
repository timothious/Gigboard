import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import ArchiveMixin, Base, IdMixin, TimestampMixin, VersionMixin

PROJECT_STATUSES = ("planned", "active", "on_hold", "completed", "cancelled")
MILESTONE_STATUSES = ("not_started", "in_progress", "completed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Project(IdMixin, TimestampMixin, VersionMixin, ArchiveMixin, Base):
    __tablename__ = "projects"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("clients.id"))
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("proposals.id"), unique=True)
    platform_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("platforms.id"))
    service_category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_categories.id"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    pricing_model: Mapped[str] = mapped_column(Text, server_default=text("'fixed'"))
    budget: Mapped[Decimal | None]
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'planned'"))
    start_date: Mapped[date | None]
    deadline: Mapped[date | None]
    completed_at: Mapped[datetime | None]
    external_id: Mapped[str | None] = mapped_column(String(200))
    external_url: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(_in("status", PROJECT_STATUSES), name="status"),
        CheckConstraint("pricing_model IN ('fixed','hourly','retainer')", name="pricing_model"),
        CheckConstraint("budget IS NULL OR budget >= 0", name="budget"),
        CheckConstraint("hourly_rate IS NULL OR hourly_rate >= 0", name="hourly_rate"),
        CheckConstraint(
            "deadline IS NULL OR start_date IS NULL OR deadline >= start_date", name="deadline_after_start"
        ),
        CheckConstraint("status <> 'completed' OR completed_at IS NOT NULL", name="completed_has_date"),
        Index(
            "uq_projects_platform_external",
            "platform_id",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index("ix_projects_client_id", "client_id"),
        Index("ix_projects_status", "status", postgresql_where=text("archived_at IS NULL")),
        Index(
            "ix_projects_deadline",
            "deadline",
            postgresql_where=text("status IN ('planned','active','on_hold')"),
        ),
        Index("ix_projects_platform_id", "platform_id"),
    )


class Milestone(IdMixin, TimestampMixin, Base):
    __tablename__ = "milestones"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(server_default=text("0"))
    due_date: Mapped[date | None]
    amount: Mapped[Decimal | None]
    status: Mapped[str] = mapped_column(Text, server_default=text("'not_started'"))
    completed_at: Mapped[datetime | None]

    __table_args__ = (
        CheckConstraint(_in("status", MILESTONE_STATUSES), name="status"),
        CheckConstraint("amount IS NULL OR amount >= 0", name="amount"),
        Index("ix_milestones_project_sort", "project_id", "sort_order"),
        Index("ix_milestones_due_date", "due_date", postgresql_where=text("status <> 'completed'")),
    )
