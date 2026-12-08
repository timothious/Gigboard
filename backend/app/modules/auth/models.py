import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, LargeBinary, String, Text, func, text
from sqlalchemy.dialects.postgresql import CITEXT, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin

AUDIT_EVENTS = (
    "setup", "login_success", "login_failed", "password_changed", "session_revoked", "token_reuse",
    "integration_connected", "integration_disconnected", "totp_enabled", "totp_disabled", "backup_code_used",
    "backup", "restore", "export", "wipe",
)  # fmt: skip


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(Text)
    failed_login_count: Mapped[int] = mapped_column(server_default=text("0"))
    locked_until: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]
    # Optional two-factor login (FR-146): the secret is encrypted; backup codes are stored hashed.
    totp_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_enabled: Mapped[bool] = mapped_column(server_default=text("false"))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)
    backup_codes: Mapped[list[str] | None] = mapped_column(JSONB)

    # BR-19: exactly one owner, guaranteed by the database as well as the service.
    __table_args__ = (Index("users_singleton", text("(true)"), unique=True),)


class AuthSession(IdMixin, TimestampMixin, Base):
    """One refresh token. Tokens in the same rotation chain share a family_id."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    family_id: Mapped[uuid.UUID]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("auth_sessions.id"))

    __table_args__ = (
        Index("ix_auth_sessions_user_id_revoked_at", "user_id", "revoked_at"),
        Index("ix_auth_sessions_family_id", "family_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )


class AuditLog(IdMixin, Base):
    """Security events (NFR-LOG-04). Never stores secrets."""

    __tablename__ = "audit_log"

    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    event: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    __table_args__ = (
        CheckConstraint(f"event IN ({', '.join(repr(e) for e in AUDIT_EVENTS)})", name="event"),
        Index("ix_audit_log_occurred_at", text("occurred_at DESC")),
    )
