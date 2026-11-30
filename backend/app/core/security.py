import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core import clock
from app.core.config import get_config

MIN_PASSWORD_LENGTH = 12

# NFR-SEC-01: Argon2id, 64 MiB memory, time cost 3, parallelism 1.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
# Used to burn equivalent time when the account does not exist.
DUMMY_HASH = _hasher.hash("gigboard-dummy-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(encoded: str, password: str) -> bool:
    try:
        return _hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    cfg = get_config()
    now = clock.now()
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": now,
        "exp": now + timedelta(minutes=cfg.access_token_minutes),
    }
    return jwt.encode(payload, cfg.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, get_config().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
