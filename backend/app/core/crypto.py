"""AES-256-GCM for integration credentials, TOTP secrets (NFR-SEC-08) and encrypted backups. Keys are
derived from SECRET_KEY, which lives in the environment and never in the database or the repository.
Changing SECRET_KEY makes stored credentials and encrypted backups unreadable: keep a copy of it."""

import json
import os
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_config

NONCE_BYTES = 12


CHUNK = 1024 * 1024
FILE_MAGIC = b"GBENC1"


def _key(purpose: bytes = b"gigboard-integration-credentials") -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(
        get_config().secret_key.encode()
    )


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


def _aad(index: int, last: bool) -> bytes:
    """Binds each chunk to its position and marks the final one, so chunks cannot be reordered or cut off."""
    return index.to_bytes(8, "big") + (b"\x01" if last else b"\x00")


def encrypt_file(src: Path, dst: Path) -> None:
    aes = AESGCM(_key(b"gigboard-backups"))
    with src.open("rb") as plain, dst.open("wb") as out:
        out.write(FILE_MAGIC)
        index, chunk = 0, plain.read(CHUNK)
        while True:
            following = plain.read(CHUNK)
            nonce = os.urandom(NONCE_BYTES)
            sealed = aes.encrypt(nonce, chunk, _aad(index, not following))
            out.write(len(sealed).to_bytes(4, "big") + nonce + sealed)
            if not following:
                return
            index, chunk = index + 1, following


def decrypt_file(src: Path, dst: Path) -> None:
    """Raises ValueError when the file was changed, truncated or encrypted with another SECRET_KEY."""
    aes = AESGCM(_key(b"gigboard-backups"))
    with src.open("rb") as sealed, dst.open("wb") as out:
        if sealed.read(len(FILE_MAGIC)) != FILE_MAGIC:
            raise ValueError("Not an encrypted Gigboard backup file.")
        index = 0
        while header := sealed.read(4):
            nonce, body = sealed.read(NONCE_BYTES), sealed.read(int.from_bytes(header, "big"))
            last = not sealed.peek(1)
            try:
                out.write(aes.decrypt(nonce, body, _aad(index, last)))
            except InvalidTag as exc:
                raise ValueError("The file is damaged or was encrypted with another SECRET_KEY.") from exc
            if last:
                return
            index += 1
        raise ValueError("The encrypted file is truncated.")
