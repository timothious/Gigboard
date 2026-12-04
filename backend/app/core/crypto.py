"""AES-256-GCM for integration credentials (NFR-SEC-08). The key is derived from SECRET_KEY, which lives
in the environment and never in the database or the repository. Changing SECRET_KEY makes stored
credentials unreadable, so integrations then ask to be connected again."""

import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_config

NONCE_BYTES = 12


def _key() -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"gigboard-integration-credentials"
    ).derive(get_config().secret_key.encode())


def encrypt(data: dict[str, Any]) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(_key()).encrypt(nonce, json.dumps(data).encode(), None)


def decrypt(blob: bytes) -> dict[str, Any] | None:
    """None when the blob was written with another key or has been tampered with."""
    try:
        plain = AESGCM(_key()).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], None)
    except InvalidTag:
        return None
    result: dict[str, Any] = json.loads(plain)
    return result
