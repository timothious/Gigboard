import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_config
from app.core.db import get_session
from app.core.entities import get_entity
from app.core.errors import AppError
from app.modules.auth.deps import CurrentAuthDep
from app.modules.files import service
from app.modules.files.schemas import AttachmentOut

router = APIRouter(tags=["attachments"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/{entity_type}/{entity_id}/attachments")
async def list_attachments(
    entity_type: str, entity_id: uuid.UUID, session: SessionDep
) -> list[AttachmentOut]:
    entity, _ = await get_entity(session, entity_type, entity_id)
    return [AttachmentOut.model_validate(a) for a in await service.list_for(session, entity, entity_id)]


@router.post("/{entity_type}/{entity_id}/attachments", status_code=201)
async def upload_attachment(
    entity_type: str,
    entity_id: uuid.UUID,
    request: Request,
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    auth: CurrentAuthDep,
) -> AttachmentOut:
    declared = int(request.headers.get("content-length") or 0)
    if declared > get_config().max_upload_bytes + 1024 * 1024:  # allow multipart overhead
        raise AppError(413, "payload_too_large", "File exceeds the upload limit.")
    entity, parent = await get_entity(session, entity_type, entity_id)
    attachment = await service.store_upload(session, entity, parent, file, auth.user)
    return AttachmentOut.model_validate(attachment)


@router.get("/attachments/{attachment_id}")
async def get_attachment(attachment_id: uuid.UUID, session: SessionDep) -> AttachmentOut:
    return AttachmentOut.model_validate(await service.get(session, attachment_id))


@router.get("/attachments/{attachment_id}/download")
async def download_attachment(attachment_id: uuid.UUID, session: SessionDep) -> FileResponse:
    attachment = await service.get(session, attachment_id)
    return FileResponse(
        service.file_path(attachment),
        media_type=attachment.mime_type,
        filename=attachment.original_name,  # sets Content-Disposition: attachment
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
async def delete_attachment(attachment_id: uuid.UUID, session: SessionDep) -> None:
    await service.delete(session, await service.get(session, attachment_id))
