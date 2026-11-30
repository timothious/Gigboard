import secrets
import uuid
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import get_session
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.modules.auth.models import AuthSession, User

ACCESS_COOKIE = "gb_access"
REFRESH_COOKIE = "gb_refresh"
CSRF_COOKIE = "gb_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class CurrentAuth:
    def __init__(self, user: User, session: AuthSession) -> None:
        self.user = user
        self.session = session


async def current_auth(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> CurrentAuth:
    """Authenticates the cookie JWT and enforces the CSRF double-submit on writes."""
    claims = decode_access_token(request.cookies.get(ACCESS_COOKIE, ""))
    if claims is None:
        raise AppError(401, "unauthenticated", "Authentication required.")
    auth_session = await session.get(AuthSession, uuid.UUID(claims["sid"]))
    if auth_session is None or auth_session.revoked_at is not None or auth_session.expires_at <= clock.now():
        raise AppError(401, "unauthenticated", "Authentication required.")
    user = await session.get(User, auth_session.user_id)
    if user is None:
        raise AppError(401, "unauthenticated", "Authentication required.")

    if request.method not in SAFE_METHODS:
        cookie = request.cookies.get(CSRF_COOKIE, "")
        header = request.headers.get(CSRF_HEADER, "")
        if not cookie or not secrets.compare_digest(cookie, header):
            raise AppError(403, "csrf_failed", "CSRF token missing or invalid.")
    return CurrentAuth(user, auth_session)


CurrentAuthDep = Annotated[CurrentAuth, Depends(current_auth)]
