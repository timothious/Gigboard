import json
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_config
from app.core.db import get_session
from app.core.errors import AppError, not_found, validation_error
from app.core.http import Page, PageParams, paginate
from app.modules.auth import service as auth_service
from app.modules.auth.deps import CurrentAuthDep
from app.modules.integrations import imports, inbox, service, sync
from app.modules.integrations.models import EmailEvent, PendingRecord, SyncLog
from app.modules.integrations.schemas import (
    AcceptIn,
    AuthorizationOut,
    BulkIn,
    BulkOut,
    DisconnectIn,
    EmailEventOut,
    IntegrationOut,
    IntegrationPatch,
    PendingOut,
    SourceOut,
    SyncLogOut,
    SyncStarted,
    TestOut,
)
from app.modules.settings import service as settings_service

DISMISSED = {"reject": "rejected", "ignore": "ignored"}
router = APIRouter(tags=["integrations"])
public = APIRouter(tags=["integrations"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _owner(session: AsyncSession, auth: CurrentAuthDep) -> dict[str, Any]:
    return await settings_service.get_all(session, auth.user)


async def _one(session: AsyncSession, integration_id: uuid.UUID) -> IntegrationOut:
    return (await service.to_out(session, [await service.get(session, integration_id)]))[0]


@router.get("/integrations")
async def list_integrations(session: SessionDep) -> list[IntegrationOut]:
    return await service.to_out(session, await sync.ensure_registry(session))


@router.get("/integrations/{integration_id}")
async def get_integration(integration_id: uuid.UUID, session: SessionDep) -> IntegrationOut:
    return await _one(session, integration_id)


@router.patch("/integrations/{integration_id}")
async def patch_integration(
    integration_id: uuid.UUID, body: IntegrationPatch, session: SessionDep
) -> IntegrationOut:
    await service.update(session, await service.get(session, integration_id), body)
    return await _one(session, integration_id)


@router.post("/integrations/{integration_id}/connect")
async def connect(integration_id: uuid.UUID, session: SessionDep) -> AuthorizationOut:
    url = await service.authorization_url(session, await service.get(session, integration_id))
    return AuthorizationOut(authorization_url=url)


@public.get("/integrations/{provider}/oauth/callback", include_in_schema=False)
async def oauth_callback(
    provider: str,
    request: Request,
    session: SessionDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Google redirects the browser here. It carries no login cookie (SameSite=Strict), so the signed-in
    owner is proven by the single-use state value instead."""
    home = get_config().public_url.rstrip("/") + "/integrations"
    if provider not in sync.ADAPTERS:
        raise not_found("Integration")
    if error or not code or not state:
        return RedirectResponse(f"{home}?error=access_denied")
    try:
        await service.complete_oauth(session, provider, code, state)
    except AppError as exc:
        return RedirectResponse(f"{home}?error={exc.code}")
    auth_service.audit(session, request, "integration_connected", {"provider": provider})
    await session.commit()
    return RedirectResponse(f"{home}?connected={provider}")


@router.post("/integrations/{integration_id}/disconnect")
async def disconnect(
    integration_id: uuid.UUID, request: Request, session: SessionDep, body: DisconnectIn | None = None
) -> IntegrationOut:
    integration = await service.get(session, integration_id)
    await service.disconnect(session, integration, delete_payloads=(body or DisconnectIn()).delete_payloads)
    auth_service.audit(session, request, "integration_disconnected", {"provider": integration.provider})
    await session.commit()
    return await _one(session, integration_id)


@router.post("/integrations/{integration_id}/test")
async def test_integration(integration_id: uuid.UUID, session: SessionDep) -> TestOut:
    ok, detail = await service.test(session, await service.get(session, integration_id))
    return TestOut(ok=ok, detail=detail)


@router.post("/integrations/{integration_id}/sync", status_code=202)
async def start_sync(integration_id: uuid.UUID, session: SessionDep) -> SyncStarted:
    entry = await sync.start(session, integration_id, "manual")
    sync.run_in_background(entry.id)
    return SyncStarted(job_id=entry.id, status="running")


@router.get("/integrations/{integration_id}/sync-logs")
async def sync_logs(
    integration_id: uuid.UUID, session: SessionDep, params: Annotated[PageParams, Depends()]
) -> Page[SyncLogOut]:
    stmt = select(SyncLog).where(SyncLog.integration_id == integration_id).order_by(SyncLog.started_at.desc())
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[SyncLogOut.model_validate(r[0]) for r in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
        total_pages=pages,
    )


def _pending_out(record: Any, event: EmailEvent | None) -> PendingOut:
    return PendingOut(
        id=record.id,
        integration_id=record.integration_id,
        target_type=record.target_type,
        action=record.action,
        confidence=float(record.confidence),
        matched_entity_id=record.matched_entity_id,
        match_candidates=record.match_candidates or [],
        proposed_data=record.proposed_data,
        source=SourceOut(
            sender=event.from_address,
            subject=event.subject,
            snippet=event.snippet,
            received_at=event.received_at,
            event_type=event.event_type,
        )
        if event
        else None,
        status=record.status,
        resolved_at=record.resolved_at,
        resulting_entity_id=record.resulting_entity_id,
        created_at=record.created_at,
    )


@router.get("/review-inbox")
async def list_inbox(
    session: SessionDep,
    params: Annotated[PageParams, Depends()],
    status: Literal["pending", "accepted", "rejected", "ignored"] | None = None,
    target_type: str | None = None,
    integration_id: uuid.UUID | None = None,
) -> Page[PendingOut]:
    stmt = inbox.list_stmt(status=status, target_type=target_type, integration_id=integration_id)
    stmt = stmt.order_by(PendingRecord.created_at.desc(), PendingRecord.id)
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[_pending_out(r, e) for r, e in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
        total_pages=pages,
    )


@router.get("/review-inbox/{record_id}")
async def get_pending(record_id: uuid.UUID, session: SessionDep) -> PendingOut:
    record = await inbox.get(session, record_id)
    event = await session.get(EmailEvent, record.email_event_id) if record.email_event_id else None
    return _pending_out(record, event)


async def _accept(
    session: AsyncSession, auth: CurrentAuthDep, record_id: uuid.UUID, body: AcceptIn
) -> PendingOut:
    owner = await _owner(session, auth)
    record = await inbox.accept(
        session,
        await inbox.get(session, record_id),
        overrides=body.overrides,
        link_to_id=body.link_to_id,
        ttl_days=int(owner["proposal_ttl_days"]),
        base_currency=str(owner["base_currency"]),
    )
    return await get_pending(record.id, session)


@router.post("/review-inbox/{record_id}/accept")
async def accept_pending(
    record_id: uuid.UUID, session: SessionDep, auth: CurrentAuthDep, body: AcceptIn | None = None
) -> PendingOut:
    return await _accept(session, auth, record_id, body or AcceptIn())


@router.post("/review-inbox/{record_id}/reject")
async def reject_pending(record_id: uuid.UUID, session: SessionDep) -> PendingOut:
    record = await inbox.dismiss(session, await inbox.get(session, record_id), "rejected")
    return await get_pending(record.id, session)


@router.post("/review-inbox/{record_id}/ignore")
async def ignore_pending(record_id: uuid.UUID, session: SessionDep) -> PendingOut:
    record = await inbox.dismiss(session, await inbox.get(session, record_id), "ignored")
    return await get_pending(record.id, session)


@router.post("/review-inbox/bulk")
async def bulk(body: BulkIn, session: SessionDep, auth: CurrentAuthDep) -> BulkOut:
    """Accept only works for records that need no extra choice; the rest are reported back as failed."""
    done, failed = 0, []
    for record_id in body.ids:
        try:
            if body.action == "accept":
                await _accept(session, auth, record_id, AcceptIn())
            else:
                await inbox.dismiss(session, await inbox.get(session, record_id), DISMISSED[body.action])
            done += 1
        except AppError:
            await session.rollback()
            failed.append(record_id)
    return BulkOut(done=done, failed=failed)


@router.get("/email-events")
async def list_events(
    session: SessionDep, params: Annotated[PageParams, Depends()], processing_status: str | None = None
) -> Page[EmailEventOut]:
    stmt = select(EmailEvent).order_by(EmailEvent.received_at.desc(), EmailEvent.id)
    if processing_status:
        stmt = stmt.where(EmailEvent.processing_status == processing_status)
    rows, total, pages = await paginate(session, stmt, params)
    return Page(
        items=[EmailEventOut.model_validate(r[0]) for r in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
        total_pages=pages,
    )


class ImportReport(BaseModel):
    entity: str
    dry_run: bool
    total: int
    new: int
    duplicates: int
    invalid: int
    created: int
    failed: list[dict[str, Any]]
    rows: list[dict[str, Any]]


async def _import(
    session: AsyncSession, auth: CurrentAuthDep, file: UploadFile, entity: str, mapping: str, dry_run: bool
) -> ImportReport:
    if entity not in imports.FIELDS:
        raise validation_error("entity", f"Choose one of: {', '.join(imports.FIELDS)}.")
    try:
        columns = {str(k): str(v) for k, v in json.loads(mapping).items()}
    except (ValueError, AttributeError) as exc:
        raise validation_error("mapping", "The mapping must be a JSON object of field to column.") from exc
    headers, rows = imports.read(await file.read(imports.MAX_BYTES + 1))
    imports.check_mapping(entity, columns, headers)
    owner = await _owner(session, auth)
    ctx = await imports.lookups(session, str(owner["base_currency"]), int(owner["proposal_ttl_days"]))
    analysed = await imports.analyse(session, entity, rows, columns, ctx)
    result: dict[str, Any] = {"created": 0, "failed": []}
    if not dry_run:
        result = await imports.commit(session, analysed, ctx)
    return ImportReport(
        entity=entity,
        dry_run=dry_run,
        total=len(analysed),
        new=sum(r.status == "new" for r in analysed),
        duplicates=sum(r.status == "duplicate" for r in analysed),
        invalid=sum(r.status == "error" for r in analysed),
        created=result["created"],
        failed=result["failed"],
        rows=[{"row": r.number, "status": r.status, "errors": r.errors} for r in imports.sample(analysed)],
    )


@router.post("/imports/csv/preview")
async def preview_import(
    session: SessionDep,
    auth: CurrentAuthDep,
    file: Annotated[UploadFile, File()],
    entity: Annotated[str, Form()],
    mapping: Annotated[str, Form()],
) -> ImportReport:
    return await _import(session, auth, file, entity, mapping, dry_run=True)


@router.post("/imports/csv/commit")
async def commit_import(
    session: SessionDep,
    auth: CurrentAuthDep,
    file: Annotated[UploadFile, File()],
    entity: Annotated[str, Form()],
    mapping: Annotated[str, Form()],
) -> ImportReport:
    return await _import(session, auth, file, entity, mapping, dry_run=False)


@router.get("/imports/csv/fields")
async def import_fields() -> dict[str, dict[str, list[str]]]:
    return {e: {"required": list(r), "optional": list(o)} for e, (r, o) in imports.FIELDS.items()}


@router.post("/email-events/{event_id}/reprocess")
async def reprocess_event(event_id: uuid.UUID, session: SessionDep) -> EmailEventOut:
    event = await sync.reprocess(session, event_id)
    return EmailEventOut.model_validate(event)
