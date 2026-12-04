import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.config import get_config
from app.core.entities import Entity
from app.core.errors import AppError, not_found
from app.modules.activity import service as activity
from app.modules.auth.models import User
from app.modules.files.models import Attachment

CHUNK = 1024 * 1024
INCOMING = ".incoming"

# FR-151: extension allow-list; the content must match, and the server decides the MIME type.
MIME_BY_EXT = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "zip": "application/zip",
    "doc": "application/msword",
    "xls": "application/vnd.ms-excel",
    "ppt": "application/vnd.ms-powerpoint",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
SIGNATURES = {
    "pdf": b"%PDF-",
    "png": b"\x89PNG\r\n\x1a\n",
    "jpg": b"\xff\xd8\xff",
    "jpeg": b"\xff\xd8\xff",
    "gif": b"GIF8",
    "zip": b"PK\x03\x04",
    "docx": b"PK\x03\x04",
    "xlsx": b"PK\x03\x04",
    "pptx": b"PK\x03\x04",
    "doc": b"\xd0\xcf\x11\xe0",
    "xls": b"\xd0\xcf\x11\xe0",
    "ppt": b"\xd0\xcf\x11\xe0",
}
TEXT_EXTS = {"txt", "md", "csv"}
EXECUTABLE_PREFIXES = (
    b"MZ",
    b"\x7fELF",
    b"#!",
    b"\xca\xfe\xba\xbe",
    b"\xcf\xfa\xed\xfe",
    b"\xce\xfa\xed\xfe",
)


def clean_filename(raw: str | None) -> str:
    name = re.sub(r"[\x00-\x1f\x7f]", "", (raw or "").replace("\\", "/").split("/")[-1]).strip()
    return name[:255] or "file"


def check_content(ext: str, head: bytes) -> None:
    if head.startswith(EXECUTABLE_PREFIXES):
        raise AppError(415, "unsupported_media_type", "Executable files are not allowed.")
    if ext in TEXT_EXTS:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            if exc.start < len(head) - 3:  # a cut-off multi-byte character at the end is fine
                raise AppError(415, "unsupported_media_type", "File is not valid text.") from exc
        if b"\x00" in head:
            raise AppError(415, "unsupported_media_type", "File is not valid text.")
    elif ext == "webp":
        if not (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
            raise AppError(415, "unsupported_media_type", "File content does not match its extension.")
    elif not head.startswith(SIGNATURES[ext]):
        raise AppError(415, "unsupported_media_type", "File content does not match its extension.")


def _path_for(sha256: str) -> Path:
    return get_config().files_dir / sha256[:2] / sha256[2:4] / sha256


async def store_upload(
    session: AsyncSession, entity: Entity, parent: Any, upload: UploadFile, user: User, *, commit: bool = True
) -> Attachment:
    cfg = get_config()
    name = clean_filename(upload.filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in MIME_BY_EXT:
        raise AppError(415, "unsupported_media_type", f"Files of type '.{ext}' are not allowed.")

    incoming = cfg.files_dir / INCOMING
    incoming.mkdir(parents=True, exist_ok=True)
    tmp = incoming / uuid.uuid4().hex
    digest = hashlib.sha256()
    size = 0
    try:
        with tmp.open("wb") as out:
            first = True
            while chunk := await upload.read(CHUNK):
                if first:
                    check_content(ext, chunk[:8192])
                    first = False
                size += len(chunk)
                if size > cfg.max_upload_bytes:
                    raise AppError(413, "payload_too_large", "File exceeds the upload limit.")
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise AppError(422, "validation_error", "The file is empty.")
        sha256 = digest.hexdigest()
        target = _path_for(sha256)
        if target.exists():
            tmp.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise

    attachment = Attachment(
        entity_type=entity.type, entity_id=parent.id, original_name=name, mime_type=MIME_BY_EXT[ext],
        size_bytes=size, sha256=sha256, storage_path=str(target.relative_to(cfg.files_dir)),
        uploaded_by=user.id,
    )  # fmt: skip
    session.add(attachment)
    await session.flush()
    activity.record(
        session, entity_type="attachment", entity_id=attachment.id, activity_type="created",
        summary=f"File attached to {entity.type}: {name}",
        changes={"parent": {"old": None, "new": f"{entity.type}:{parent.id}"}},
        client_id=entity.client_id_of(parent),
        project_id=entity.project_id_of(parent),
    )  # fmt: skip
    if commit:
        await session.commit()
    return attachment


async def list_for(session: AsyncSession, entity: Entity, entity_id: uuid.UUID) -> list[Attachment]:
    stmt = (
        select(Attachment)
        .where(
            Attachment.entity_type == entity.type,
            Attachment.entity_id == entity_id,
            Attachment.deleted_at.is_(None),
        )
        .order_by(Attachment.created_at.desc())
    )
    return list((await session.execute(stmt)).scalars())


async def get(session: AsyncSession, attachment_id: uuid.UUID) -> Attachment:
    attachment = await session.get(Attachment, attachment_id)
    if attachment is None or attachment.deleted_at is not None:
        raise not_found("Attachment")
    return attachment


def file_path(attachment: Attachment) -> Path:
    path = get_config().files_dir / attachment.storage_path
    if not path.is_file():
        raise not_found("Stored file")
    return path


async def delete(session: AsyncSession, attachment: Attachment) -> None:
    """Soft delete. The physical file stays until a later garbage-collection job."""
    attachment.deleted_at = clock.now()
    activity.record(
        session, entity_type="attachment", entity_id=attachment.id, activity_type="deleted",
        summary=f"Attachment removed: {attachment.original_name}",
    )  # fmt: skip
    await session.commit()
