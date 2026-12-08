import os
import tempfile
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.core.db import get_session
from app.core.errors import not_found, validation_error
from app.core.http import Page, PageParams, paginate
from app.modules.auth import service as auth_service
from app.modules.auth.deps import CurrentAuthDep
from app.modules.auth.models import AuditLog
from app.modules.system import backups, export, service
from app.modules.system.schemas import (
    AuditOut,
    BackupIn,
    BackupOut,
    BackupStarted,
    RestoreIn,
    RestoreOut,
    WipeIn,
    WipeOut,
)

router = APIRouter(tags=["system"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _out(row: dict[str, Any]) -> BackupOut:
    return BackupOut(**{**row, "attachments": len(row.get("attachments", []))})


def _backup_path(backup_id: str) -> None:
    try:
        backups.path_of(backup_id)
    except backups.BackupError as exc:
        raise not_found("Backup") from exc


@router.get("/backups")
async def list_backups() -> list[BackupOut]:
    return [_out(r) for r in backups.listing()]


@router.post("/backups", status_code=202)
async def create_backup(session: SessionDep, body: BackupIn | None = None) -> BackupStarted:
    encrypt = (body or BackupIn()).encrypt
    service.start_in_background(
        "manual", encrypt if encrypt is not None else await service.encrypt_default(session)
    )
    return BackupStarted(status="running")


@router.post("/backups/upload", status_code=201)
async def upload_backup(file: Annotated[UploadFile, File()]) -> BackupOut:
    """Adds a backup downloaded earlier (for example from another machine), then verifies it."""
    try:
        backup_id = backups.import_zip(file.file)
    except (backups.BackupError, ValueError, KeyError) as exc:
        raise validation_error("file", str(exc) or "This is not a Gigboard backup file.") from exc
    backups.verify(backup_id)
    return _out(next(r for r in backups.listing() if r["id"] == backup_id))


@router.post("/backups/{backup_id}/verify")
async def verify_backup(backup_id: str) -> BackupOut:
    _backup_path(backup_id)
    backups.verify(backup_id)
    return _out(next(r for r in backups.listing() if r["id"] == backup_id))


@router.get("/backups/{backup_id}/download", response_model=None)
async def download_backup(backup_id: str) -> FileResponse:
    _backup_path(backup_id)
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)  # noqa: SIM115
    with handle:
        backups.zip_backup(backup_id, handle)
    return FileResponse(
        handle.name,
        media_type="application/zip",
        filename=f"{backup_id}.zip",
        background=BackgroundTask(os.unlink, handle.name),
    )


@router.post("/backups/{backup_id}/restore")
async def restore_backup(backup_id: str, body: RestoreIn, request: Request) -> RestoreOut:
    if body.confirm_phrase != service.RESTORE_PHRASE:
        raise validation_error("confirm_phrase", f"Type {service.RESTORE_PHRASE} to confirm.")
    return RestoreOut(**await service.restore(request, backup_id))


@router.get("/export/full", response_model=None)
async def export_full(request: Request, session: SessionDep) -> FileResponse:
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)  # noqa: SIM115
    with handle:
        await export.write_zip(session, handle, await service.schema_revision(session))
    auth_service.audit(session, request, "export", {"kind": "full"})
    await session.commit()
    return FileResponse(
        handle.name,
        media_type="application/zip",
        filename="gigboard-export.zip",
        background=BackgroundTask(os.unlink, handle.name),
    )


@router.get("/export/{entity}.csv", response_model=None)
async def export_csv(entity: str, request: Request, session: SessionDep) -> Response:
    if entity not in export.CSV_ENTITIES:
        raise not_found("Export")
    body = await export.entity_csv(session, entity)
    auth_service.audit(session, request, "export", {"kind": entity})
    await session.commit()
    return Response(
        body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{entity}.csv"'}
    )


@router.post("/system/wipe")
async def wipe(body: WipeIn, request: Request, auth: CurrentAuthDep, session: SessionDep) -> WipeOut:
    if body.confirm_phrase != service.WIPE_PHRASE:
        raise validation_error("confirm_phrase", f"Type {service.WIPE_PHRASE} to confirm.")
    return WipeOut(snapshot=await service.wipe(session, request, auth.user, body.password))


@router.get("/audit-log")
async def audit_log(session: SessionDep, params: Annotated[PageParams, Depends()]) -> Page[AuditOut]:
    stmt = select(AuditLog).order_by(AuditLog.occurred_at.desc(), AuditLog.id)
    rows, total, pages = await paginate(session, stmt, params)
    items = [
        AuditOut(
            id=a.id,
            occurred_at=a.occurred_at,
            event=a.event,
            ip=str(a.ip) if a.ip else None,
            user_agent=a.user_agent,
            details=a.details,
        )
        for (a,) in rows
    ]
    return Page(items=items, page=params.page, page_size=params.page_size, total=total, total_pages=pages)
