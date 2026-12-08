import uuid
from typing import Annotated

import segno
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_config
from app.core.db import get_session
from app.core.errors import AppError
from app.modules.auth import service
from app.modules.auth.deps import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    CurrentAuthDep,
)
from app.modules.auth.models import AuthSession, User
from app.modules.auth.schemas import (
    BackupCodesOut,
    ChangePasswordIn,
    CsrfOut,
    LoginIn,
    LoginOut,
    MeOut,
    SessionOut,
    SetupIn,
    SetupStatusOut,
    TotpCodeIn,
    TotpDisableIn,
    TotpSetupOut,
    UserOut,
)
from app.modules.settings import service as settings_service

public = APIRouter(tags=["auth"])
protected = APIRouter(tags=["auth"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _set_cookies(response: Response, user: User, row: AuthSession, refresh_token: str, csrf: str) -> int:
    cfg = get_config()
    access_seconds = cfg.access_token_minutes * 60
    common = {"secure": cfg.cookie_secure, "samesite": "strict"}
    response.set_cookie(
        ACCESS_COOKIE, service.issue_access_token(user, row), max_age=access_seconds,
        httponly=True, path="/", **common,  # type: ignore[arg-type]
    )  # fmt: skip
    response.set_cookie(
        REFRESH_COOKIE, refresh_token, max_age=cfg.refresh_token_days * 86400,
        httponly=True, path="/api/v1/auth", **common,  # type: ignore[arg-type]
    )  # fmt: skip
    response.set_cookie(
        CSRF_COOKIE, csrf, max_age=cfg.refresh_token_days * 86400,
        httponly=False, path="/", **common,  # type: ignore[arg-type]
    )  # fmt: skip
    return access_seconds


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE, path="/")


@public.get("/setup/status")
async def setup_status(session: SessionDep) -> SetupStatusOut:
    return SetupStatusOut(setup_required=await service.setup_required(session))


@public.post("/setup", status_code=201)
async def setup(body: SetupIn, request: Request, response: Response, session: SessionDep) -> LoginOut:
    user = await service.create_owner(session, request, body.email, body.display_name, body.password)
    _, row, token = await service.login(session, request, body.email, body.password)
    csrf = service.new_csrf_token()
    expires = _set_cookies(response, user, row, token, csrf)
    return LoginOut(user=UserOut.model_validate(user), csrf_token=csrf, access_expires_in=expires)


@public.post("/auth/login")
async def login(body: LoginIn, request: Request, response: Response, session: SessionDep) -> LoginOut:
    user, row, token = await service.login(session, request, body.email, body.password, body.totp_code)
    csrf = service.new_csrf_token()
    expires = _set_cookies(response, user, row, token, csrf)
    return LoginOut(user=UserOut.model_validate(user), csrf_token=csrf, access_expires_in=expires)


@public.post("/auth/refresh")
async def refresh(request: Request, response: Response, session: SessionDep) -> LoginOut:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "unauthenticated", "Session expired. Please sign in again.")
    user, row, new_token = await service.refresh(session, request, token)
    csrf = service.new_csrf_token()
    expires = _set_cookies(response, user, row, new_token, csrf)
    return LoginOut(user=UserOut.model_validate(user), csrf_token=csrf, access_expires_in=expires)


@protected.post("/auth/logout", status_code=204)
async def logout(auth: CurrentAuthDep, response: Response, session: SessionDep) -> None:
    await service.revoke_session(session, auth.session.id)
    await session.commit()
    _clear_cookies(response)


@protected.get("/auth/csrf")
async def csrf(response: Response) -> CsrfOut:
    cfg = get_config()
    token = service.new_csrf_token()
    response.set_cookie(
        CSRF_COOKIE, token, max_age=cfg.refresh_token_days * 86400,
        httponly=False, path="/", secure=cfg.cookie_secure, samesite="strict",
    )  # fmt: skip
    return CsrfOut(csrf_token=token)


@protected.get("/auth/me")
async def me(auth: CurrentAuthDep, session: SessionDep) -> MeOut:
    return MeOut(
        user=UserOut.model_validate(auth.user),
        settings=await settings_service.get_all(session, auth.user),
    )


@protected.post("/auth/change-password", status_code=204)
async def change_password(
    body: ChangePasswordIn, request: Request, auth: CurrentAuthDep, session: SessionDep
) -> None:
    await service.change_password(
        session, request, auth.user, auth.session, body.current_password, body.new_password
    )


@protected.get("/auth/sessions")
async def list_sessions(auth: CurrentAuthDep, session: SessionDep) -> list[SessionOut]:
    rows = await service.list_sessions(session, auth.user)
    return [
        SessionOut(
            id=r.id, user_agent=r.user_agent, ip=str(r.ip) if r.ip else None,
            created_at=r.created_at, expires_at=r.expires_at, current=r.id == auth.session.id,
        )
        for r in rows
    ]  # fmt: skip


@protected.delete("/auth/sessions/{session_id}", status_code=204)
async def revoke_session(
    session_id: uuid.UUID, request: Request, auth: CurrentAuthDep, session: SessionDep
) -> None:
    await service.revoke_session_family(session, request, auth.user, session_id)


@protected.post("/auth/2fa/enroll")
async def enroll_totp(auth: CurrentAuthDep, session: SessionDep) -> TotpSetupOut:
    secret, uri = await service.start_totp(session, auth.user)
    return TotpSetupOut(secret=secret, otpauth_uri=uri, qr_svg=segno.make(uri, error="m").svg_inline(scale=5))


@protected.post("/auth/2fa/verify")
async def verify_totp(
    body: TotpCodeIn, request: Request, auth: CurrentAuthDep, session: SessionDep
) -> BackupCodesOut:
    return BackupCodesOut(backup_codes=await service.enable_totp(session, request, auth.user, body.code))


@protected.post("/auth/2fa/disable", status_code=204)
async def disable_totp(
    body: TotpDisableIn, request: Request, auth: CurrentAuthDep, session: SessionDep
) -> None:
    await service.disable_totp(session, request, auth.user, body.password, body.code)
