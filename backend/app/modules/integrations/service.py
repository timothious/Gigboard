import contextlib
import hashlib
import secrets as token_source
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, crypto
from app.core.config import get_config
from app.core.errors import AppError, conflict, not_found
from app.modules.integrations.base import AdapterError, NeedsReauth
from app.modules.integrations.models import EmailEvent, Integration, PendingRecord
from app.modules.integrations.schemas import IntegrationOut, IntegrationPatch
from app.modules.integrations.sync import ADAPTERS, secrets_of

STATE_MINUTES = 10


def redirect_uri(provider: str) -> str:
    return f"{get_config().public_url.rstrip('/')}/api/v1/integrations/{provider}/oauth/callback"


async def get(session: AsyncSession, integration_id: uuid.UUID) -> Integration:
    integration = await session.get(Integration, integration_id)
    if integration is None:
        raise not_found("Integration")
    return integration


async def to_out(session: AsyncSession, integrations: list[Integration]) -> list[IntegrationOut]:
    stmt = select(PendingRecord.integration_id, func.count()).where(PendingRecord.status == "pending")
    queued = dict((await session.execute(stmt.group_by(PendingRecord.integration_id))).all())
    return [
        IntegrationOut(
            **{
                f: getattr(i, f)
                for f in IntegrationOut.model_fields
                if f not in ("connected", "has_client_secret", "config", "queue_size", "redirect_uri")
            },
            connected=i.credentials_enc is not None and i.status != "disconnected",
            has_client_secret=bool(i.config.get("client_secret_set")),
            config={k: v for k, v in i.config.items() if k not in ("client_secret_set", "oauth_state")},
            queue_size=queued.get(i.id, 0),
            redirect_uri=redirect_uri(i.provider),
        )
        for i in integrations
    ]


async def update(session: AsyncSession, integration: Integration, body: IntegrationPatch) -> Integration:
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if changes.get("is_enabled") and integration.status == "disconnected":
        raise conflict("not_connected", "Connect the integration before enabling it.")
    if "config" in changes:
        integration.config = {**integration.config, **changes["config"]}
    if "client_secret" in changes:
        stored = secrets_of(integration) or {}
        integration.credentials_enc = crypto.encrypt({**stored, "client_secret": changes["client_secret"]})
        integration.config = {**integration.config, "client_secret_set": True}
    for key in ("is_enabled", "sync_interval_minutes", "auto_accept"):
        if key in changes:
            setattr(integration, key, changes[key])
    await session.commit()
    return integration


async def authorization_url(session: AsyncSession, integration: Integration) -> str:
    """Starts OAuth. The state value is random, single-use and expires, which protects the callback."""
    secrets = secrets_of(integration) or {}
    if not integration.config.get("client_id") or not secrets.get("client_secret"):
        raise conflict("not_configured", "Enter the Google OAuth client id and secret first.")
    state = token_source.token_urlsafe(32)
    expires = (clock.now() + timedelta(minutes=STATE_MINUTES)).isoformat()
    integration.config = {
        **integration.config,
        "oauth_state": {"hash": hashlib.sha256(state.encode()).hexdigest(), "expires": expires},
    }
    await session.commit()
    return ADAPTERS[integration.provider].authorization_url(
        integration.config, redirect_uri(integration.provider), state
    )


async def complete_oauth(session: AsyncSession, provider: str, code: str, state: str) -> Integration:
    integration = (
        await session.execute(select(Integration).where(Integration.provider == provider))
    ).scalar_one_or_none()
    pending = integration.config.get("oauth_state") if integration else None
    valid = (
        pending is not None
        and pending["hash"] == hashlib.sha256(state.encode()).hexdigest()
        and pending["expires"] > clock.now().isoformat()
    )
    if integration is None or not valid:
        raise AppError(400, "bad_request", "The sign-in link is invalid or has expired. Start again.")
    integration.config = {k: v for k, v in integration.config.items() if k != "oauth_state"}  # single use
    stored = await ADAPTERS[provider].exchange_code(
        integration.config, secrets_of(integration) or {}, redirect_uri(provider), code
    )
    integration.credentials_enc = crypto.encrypt(stored)
    integration.status, integration.last_error, integration.consecutive_failures = "idle", None, 0
    integration.paused_until = None
    await session.commit()
    return integration


async def disconnect(
    session: AsyncSession, integration: Integration, *, delete_payloads: bool
) -> Integration:
    """Revokes at the provider (best effort) and deletes the tokens (FR-135, AC-INT-13)."""
    stored = secrets_of(integration)
    if stored:
        with contextlib.suppress(AdapterError):  # the tokens are deleted here regardless
            await ADAPTERS[integration.provider].revoke(stored)
    integration.credentials_enc, integration.cursor = None, None
    integration.status, integration.is_enabled, integration.paused_until = "disconnected", False, None
    integration.config = {
        k: v for k, v in integration.config.items() if k not in ("client_secret_set", "oauth_state")
    }
    if delete_payloads:
        await session.execute(delete(EmailEvent).where(EmailEvent.integration_id == integration.id))
    await session.commit()
    return integration


async def test(session: AsyncSession, integration: Integration) -> tuple[bool, str]:
    stored = secrets_of(integration)
    if stored is None:
        return False, "Not connected."
    try:
        detail, stored = await ADAPTERS[integration.provider].check(integration.config, stored)
    except NeedsReauth as exc:
        integration.status, integration.last_error = "needs_reauth", str(exc)
        await session.commit()
        return False, str(exc)
    except AdapterError as exc:
        return False, str(exc)
    integration.credentials_enc = crypto.encrypt(stored)
    await session.commit()
    return True, detail
