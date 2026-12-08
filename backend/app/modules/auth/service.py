import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, crypto
from app.core.config import get_config
from app.core.errors import AppError, not_found, validation_error
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)
from app.modules.auth import totp
from app.modules.auth.models import AuditLog, AuthSession, User

MAX_FAILURES = 5
THROTTLE_WINDOW_SECONDS = 15 * 60
MAX_LOCK_MINUTES = 24 * 60

# NFR-SEC-04: per-IP limit on failed logins. In-process is enough for one backend worker.
_ip_failures: dict[str, deque[float]] = defaultdict(deque)


def reset_throttle() -> None:
    _ip_failures.clear()


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def audit(
    session: AsyncSession, request: Request | None, event: str, details: dict[str, str] | None = None
) -> None:
    session.add(
        AuditLog(
            event=event,
            ip=_client_ip(request) if request else None,
            user_agent=request.headers.get("user-agent") if request else None,
            details=details,
        )
    )


async def get_owner(session: AsyncSession) -> User | None:
    return (await session.execute(select(User).limit(1))).scalar_one_or_none()


async def setup_required(session: AsyncSession) -> bool:
    return await get_owner(session) is None


async def create_owner(
    session: AsyncSession, request: Request, email: str, display_name: str, password: str
) -> User:
    if not await setup_required(session):
        raise AppError(403, "forbidden", "Setup has already been completed.")
    user = User(email=email, display_name=display_name, password_hash=hash_password(password))
    session.add(user)
    audit(session, request, "setup")
    try:
        await session.commit()
    except IntegrityError as exc:  # lost a race with a concurrent setup
        await session.rollback()
        raise AppError(403, "forbidden", "Setup has already been completed.") from exc
    return user


async def start_session(
    session: AsyncSession, request: Request, user: User, family_id: uuid.UUID | None = None
) -> tuple[AuthSession, str]:
    token = new_token()
    row = AuthSession(
        user_id=user.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_token(token),
        user_agent=request.headers.get("user-agent"),
        ip=_client_ip(request),
        expires_at=clock.now() + timedelta(days=get_config().refresh_token_days),
    )
    session.add(row)
    await session.flush()
    return row, token


def issue_access_token(user: User, row: AuthSession) -> str:
    return create_access_token(user.id, row.id)


async def login(
    session: AsyncSession, request: Request, email: str, password: str, totp_code: str | None = None
) -> tuple[User, AuthSession, str]:
    ip = _client_ip(request) or "unknown"
    failures = _ip_failures[ip]
    cutoff = time.monotonic() - THROTTLE_WINDOW_SECONDS
    while failures and failures[0] < cutoff:
        failures.popleft()
    if len(failures) >= MAX_FAILURES:
        raise AppError(429, "rate_limited", "Too many attempts. Try again later.")

    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    now = clock.now()
    if user and user.locked_until and user.locked_until > now:
        raise AppError(423, "account_locked", "Too many attempts. Try again later.")

    password_ok = verify_password(user.password_hash if user else DUMMY_HASH, password) and user is not None
    second_factor_ok = True
    if password_ok and user and user.totp_enabled:  # the second factor is only looked at after the password
        if not totp_code:
            raise AppError(401, "totp_required", "Enter the code from your authenticator app.")
        second_factor_ok = _second_factor(session, request, user, totp_code)
    if not password_ok or not second_factor_ok or not user:
        failures.append(time.monotonic())
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_FAILURES:
                minutes = min(15 * 2 ** (user.failed_login_count - MAX_FAILURES), MAX_LOCK_MINUTES)
                user.locked_until = now + timedelta(minutes=minutes)
        audit(session, request, "login_failed")
        await session.commit()
        if password_ok:
            raise AppError(401, "invalid_totp", "That code is not valid. Try the current one.")
        raise AppError(401, "unauthenticated", "Invalid email or password.")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    row, token = await start_session(session, request, user)
    audit(session, request, "login_success")
    await session.commit()
    return user, row, token


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        update(AuthSession)
        .where(AuthSession.family_id == family_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )


async def refresh(session: AsyncSession, request: Request, token: str) -> tuple[User, AuthSession, str]:
    """Rotates the refresh token. Presenting an already-rotated token revokes the family."""
    row = (
        await session.execute(
            select(AuthSession).where(AuthSession.token_hash == hash_token(token)).with_for_update()
        )
    ).scalar_one_or_none()
    invalid = AppError(401, "unauthenticated", "Session expired. Please sign in again.")
    if row is None or row.expires_at <= clock.now():
        raise invalid
    if row.revoked_at is not None:
        if row.replaced_by is not None:
            await _revoke_family(session, row.family_id)
            audit(session, request, "token_reuse")
            await session.commit()
        raise invalid
    user = await session.get(User, row.user_id)
    if user is None:
        raise invalid
    new_row, new_token_value = await start_session(session, request, user, row.family_id)
    row.revoked_at = clock.now()
    row.replaced_by = new_row.id
    await session.commit()
    return user, new_row, new_token_value


async def revoke_session(session: AsyncSession, session_id: uuid.UUID) -> None:
    await session.execute(
        update(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )


async def list_sessions(session: AsyncSession, user: User) -> list[AuthSession]:
    stmt = (
        select(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > clock.now(),
        )
        .order_by(AuthSession.created_at.desc())
    )
    return list((await session.execute(stmt)).scalars())


async def revoke_session_family(
    session: AsyncSession, request: Request, user: User, session_id: uuid.UUID
) -> None:
    row = await session.get(AuthSession, session_id)
    if row is None or row.user_id != user.id:
        raise not_found("Session")
    await _revoke_family(session, row.family_id)
    audit(session, request, "session_revoked", {"session_id": str(session_id)})
    await session.commit()


async def change_password(
    session: AsyncSession,
    request: Request,
    user: User,
    current_session: AuthSession,
    current_password: str,
    new_password: str,
) -> None:
    if not verify_password(user.password_hash, current_password):
        raise AppError(401, "unauthenticated", "Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.family_id != current_session.family_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=clock.now())
    )
    audit(session, request, "password_changed")
    await session.commit()


def _second_factor(session: AsyncSession, request: Request, user: User, code: str) -> bool:
    """A current authenticator code, or one of the backup codes (each works once)."""
    secret = (crypto.decrypt(user.totp_secret_enc) or {}).get("secret") if user.totp_secret_enc else None
    digits = code.strip().replace(" ", "")
    if secret and digits.isdigit():
        step = totp.matching_step(secret, digits, clock.now().timestamp(), user.totp_last_step)
        if step is not None:
            user.totp_last_step = step
            return True
        return False
    hashed = totp.hash_backup_code(code)
    if hashed in (user.backup_codes or []):
        user.backup_codes = [c for c in user.backup_codes or [] if c != hashed]
        audit(session, request, "backup_code_used", {"remaining": str(len(user.backup_codes))})
        return True
    return False


async def start_totp(session: AsyncSession, user: User) -> tuple[str, str]:
    """Stores a new, not yet active secret and returns it with its otpauth:// URI for the QR code."""
    if user.totp_enabled:
        raise AppError(409, "conflict", "Two-step sign-in is already on. Turn it off first to change it.")
    secret = totp.new_secret()
    user.totp_secret_enc = crypto.encrypt({"secret": secret})
    await session.commit()
    return secret, totp.provisioning_uri(secret, user.email)


async def enable_totp(session: AsyncSession, request: Request, user: User, code: str) -> list[str]:
    """Turns two-step sign-in on once the app shows a matching code. Returns the backup codes, once."""
    secret = (crypto.decrypt(user.totp_secret_enc) or {}).get("secret") if user.totp_secret_enc else None
    if user.totp_enabled or secret is None:
        raise AppError(409, "conflict", "Start the setup again.")
    step = totp.matching_step(secret, code.strip(), clock.now().timestamp(), None)
    if step is None:
        raise validation_error("code", "That code does not match.")
    codes = totp.new_backup_codes()
    user.totp_enabled, user.totp_last_step = True, step
    user.backup_codes = [totp.hash_backup_code(c) for c in codes]
    audit(session, request, "totp_enabled")
    await session.commit()
    return codes


async def disable_totp(session: AsyncSession, request: Request, user: User, password: str, code: str) -> None:
    if not user.totp_enabled:
        return
    if not verify_password(user.password_hash, password) or not _second_factor(session, request, user, code):
        raise AppError(401, "unauthenticated", "The password or code is incorrect.")
    user.totp_enabled, user.totp_secret_enc, user.totp_last_step, user.backup_codes = False, None, None, None
    audit(session, request, "totp_disabled")
    await session.commit()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(24)
