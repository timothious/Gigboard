import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, MetaData, Numeric, func, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_config
from app.core.errors import validation_error

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

engine = create_async_engine(get_config().database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Timestamps are always timestamptz (NFR-DI-06); money is numeric(14,2) unless overridden.
    type_annotation_map = {datetime: DateTime(timezone=True), Decimal: Numeric(14, 2)}
    # Fetch server-generated values (updated_at) so async code never lazy-loads them.
    __mapper_args__ = {"eager_defaults": True}


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class VersionMixin:
    """Optimistic concurrency counter (NFR-DI-04); call touch() on every update."""

    version: Mapped[int] = mapped_column(server_default=text("1"))

    def touch(self) -> None:
        self.version += 1


class ArchiveMixin:
    """Soft delete (BR-12): archived rows are hidden from default lists."""

    archived_at: Mapped[datetime | None]


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request. Services commit at their own boundary."""
    async with SessionLocal() as session:
        yield session


async def ensure_exists(session: AsyncSession, model: type[Base], id_: Any, field: str) -> None:
    """422 on the given field when a referenced row does not exist."""
    if id_ is not None and await session.get(model, id_) is None:
        raise validation_error(field, "Referenced record does not exist.")
