import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin
from app.modules.activity.models import entity_type_check


class Platform(IdMixin, TimestampMixin, Base):
    __tablename__ = "platforms"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(Text)
    fee_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    color: Mapped[str | None] = mapped_column(String(7))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    is_system: Mapped[bool] = mapped_column(server_default=text("false"))

    __table_args__ = (
        CheckConstraint("kind IN ('marketplace','social','direct','email','other')", name="kind"),
        CheckConstraint("fee_percent IS NULL OR fee_percent BETWEEN 0 AND 100", name="fee_percent"),
        CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name="color"),
    )


class ServiceCategory(IdMixin, TimestampMixin, Base):
    __tablename__ = "service_categories"

    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("service_categories.id"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))

    __table_args__ = (Index("uq_service_categories_name_lower", func.lower(name), unique=True),)


class ExpenseCategory(IdMixin, TimestampMixin, Base):
    __tablename__ = "expense_categories"

    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    is_tax_deductible: Mapped[bool | None]

    __table_args__ = (Index("uq_expense_categories_name_lower", func.lower(name), unique=True),)


class Currency(Base):
    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    symbol: Mapped[str | None] = mapped_column(String(8))
    minor_unit: Mapped[int] = mapped_column(SmallInteger, server_default=text("2"))
    is_enabled: Mapped[bool] = mapped_column(server_default=text("true"))

    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z]{3}$'", name="code"),
        CheckConstraint("minor_unit BETWEEN 0 AND 4", name="minor_unit"),
    )


class ExchangeRate(IdMixin, TimestampMixin, Base):
    __tablename__ = "exchange_rates"

    from_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    to_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    rate_date: Mapped[date]
    source: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("from_currency", "to_currency", "rate_date"),
        CheckConstraint("rate > 0", name="rate"),
        CheckConstraint("from_currency <> to_currency", name="distinct_currencies"),
        CheckConstraint("source IN ('manual','fetched')", name="source"),
        Index("ix_exchange_rates_lookup", "from_currency", "to_currency", text("rate_date DESC")),
    )


class Tag(IdMixin, TimestampMixin, Base):
    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(CITEXT, unique=True)
    color: Mapped[str | None] = mapped_column(String(7))

    __table_args__ = (CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name="color"),)


class Tagging(Base):
    __tablename__ = "taggings"

    tag_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"))
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID]

    __table_args__ = (
        PrimaryKeyConstraint("tag_id", "entity_type", "entity_id"),
        CheckConstraint(entity_type_check("entity_type"), name="entity_type"),
        Index("ix_taggings_entity", "entity_type", "entity_id"),
    )
