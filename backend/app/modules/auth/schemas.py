import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import EmailStr, Field

from app.core.http import RequestModel, ResponseModel
from app.core.security import MIN_PASSWORD_LENGTH

Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=256)]


class SetupIn(RequestModel):
    email: EmailStr
    display_name: Annotated[str, Field(min_length=1, max_length=120)]
    password: Password


class LoginIn(RequestModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=256)]
    totp_code: Annotated[str, Field(max_length=20)] | None = None


class TotpCodeIn(RequestModel):
    code: Annotated[str, Field(min_length=6, max_length=20)]


class TotpDisableIn(RequestModel):
    password: Annotated[str, Field(max_length=256)]
    code: Annotated[str, Field(min_length=6, max_length=20)]


class TotpSetupOut(ResponseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class BackupCodesOut(ResponseModel):
    backup_codes: list[str]


class ChangePasswordIn(RequestModel):
    current_password: Annotated[str, Field(max_length=256)]
    new_password: Password


class UserOut(ResponseModel):
    id: uuid.UUID
    email: str
    display_name: str
    totp_enabled: bool


class LoginOut(ResponseModel):
    user: UserOut
    csrf_token: str
    access_expires_in: int


class MeOut(ResponseModel):
    user: UserOut
    settings: dict[str, Any]


class CsrfOut(ResponseModel):
    csrf_token: str


class SetupStatusOut(ResponseModel):
    setup_required: bool


class SessionOut(ResponseModel):
    id: uuid.UUID
    user_agent: str | None
    ip: str | None
    created_at: datetime
    expires_at: datetime
    current: bool
