"""Gmail adapter (FR-130). Read-only: the only scope requested is gmail.readonly, and the only calls made
are GETs to the Gmail API plus the OAuth token and revoke endpoints. Nothing is sent, deleted or modified."""

import base64
import time
from datetime import UTC, datetime
from email.utils import parseaddr
from typing import Any
from urllib.parse import urlencode

from app.modules.integrations import net
from app.modules.integrations.base import AdapterError, FetchResult, NeedsReauth, RawMessage

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
PAGE_SIZE = 50
FIRST_SYNC_DAYS = 14
DEFAULT_SENDERS = ("upwork.com", "fiverr.com")


def _query(config: dict[str, Any], cursor: dict[str, Any] | None) -> str:
    senders = config.get("senders") or list(DEFAULT_SENDERS)
    parts = [f"from:({' OR '.join(senders)})"]
    parts += [f"label:{label}" for label in config.get("labels") or []]
    after = (cursor or {}).get("after") or int(time.time()) - FIRST_SYNC_DAYS * 86400
    return " ".join(parts) + f" after:{after}"


def _text_of(payload: dict[str, Any]) -> str:
    """The plain-text parts of a Gmail message payload, decoded."""
    chunks: list[str] = []
    stack = [payload]
    while stack:
        part = stack.pop()
        stack.extend(part.get("parts") or [])
        data = (part.get("body") or {}).get("data")
        if data and part.get("mimeType", "").startswith("text/plain"):
            chunks.append(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace"))
    return "\n".join(chunks)


class GmailAdapter:
    provider = "gmail"
    title = "Gmail"

    def authorization_url(self, config: dict[str, Any], redirect_uri: str, state: str) -> str:
        params = {
            "client_id": config.get("client_id", ""),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    async def _token(self, form: dict[str, str]) -> dict[str, Any]:
        response = await net.call("POST", TOKEN_URL, data=form)
        body = response.json()
        if response.status_code != 200:
            if body.get("error") == "invalid_grant":
                raise NeedsReauth("Google no longer accepts the saved access. Connect Gmail again.")
            raise AdapterError(
                f"Google refused the request: {body.get('error_description') or body.get('error')}."
            )
        result: dict[str, Any] = body
        return result

    async def exchange_code(
        self, config: dict[str, Any], secrets: dict[str, Any], redirect_uri: str, code: str
    ) -> dict[str, Any]:
        body = await self._token(
            {
                "code": code,
                "client_id": config.get("client_id", ""),
                "client_secret": secrets.get("client_secret", ""),
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
        )
        if "refresh_token" not in body:
            raise AdapterError(
                "Google returned no refresh token. Remove the app's access in your Google account and retry."
            )
        return {
            "client_secret": secrets.get("client_secret", ""),
            "access_token": body["access_token"],
            "refresh_token": body["refresh_token"],
            "expires_at": time.time() + int(body.get("expires_in", 3600)),
        }

    async def _fresh(self, config: dict[str, Any], secrets: dict[str, Any]) -> dict[str, Any]:
        if secrets.get("access_token") and secrets.get("expires_at", 0) > time.time() + 60:
            return secrets
        if not secrets.get("refresh_token"):
            raise NeedsReauth("Gmail is not connected.")
        body = await self._token(
            {
                "refresh_token": secrets["refresh_token"],
                "client_id": config.get("client_id", ""),
                "client_secret": secrets.get("client_secret", ""),
                "grant_type": "refresh_token",
            }
        )
        return {
            **secrets,
            "access_token": body["access_token"],
            "expires_at": time.time() + int(body.get("expires_in", 3600)),
        }

    async def _get(self, secrets: dict[str, Any], path: str, **params: Any) -> dict[str, Any]:
        response = await net.call(
            "GET",
            f"{API}/{path}",
            params=params,
            headers={"Authorization": f"Bearer {secrets['access_token']}"},
        )
        if response.status_code in (401, 403):
            raise NeedsReauth("Gmail rejected the saved access. Connect Gmail again.")
        if response.status_code != 200:
            raise AdapterError(f"Gmail returned status {response.status_code}.")
        result: dict[str, Any] = response.json()
        return result

    async def check(self, config: dict[str, Any], secrets: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        secrets = await self._fresh(config, secrets)
        profile = await self._get(secrets, "profile")
        return f"Connected as {profile.get('emailAddress', 'unknown')}", secrets

    async def fetch(
        self, config: dict[str, Any], secrets: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[FetchResult, dict[str, Any]]:
        secrets = await self._fresh(config, secrets)
        listing = await self._get(secrets, "messages", q=_query(config, cursor), maxResults=PAGE_SIZE)
        messages: list[RawMessage] = []
        for ref in listing.get("messages", []):
            full = await self._get(secrets, f"messages/{ref['id']}", format="full")
            headers = {h["name"].lower(): h["value"] for h in full.get("payload", {}).get("headers", [])}
            messages.append(
                RawMessage(
                    provider_message_id=full["id"],
                    thread_id=full.get("threadId"),
                    received_at=datetime.fromtimestamp(int(full.get("internalDate", 0)) / 1000, UTC),
                    from_address=parseaddr(headers.get("from", ""))[1],
                    subject=headers.get("subject", "")[:500],
                    snippet=full.get("snippet", "")[:500],
                    body=_text_of(full.get("payload", {})),
                )
            )
        newest = max((int(m.received_at.timestamp()) for m in messages), default=(cursor or {}).get("after"))
        # Gmail's after: is inclusive by day-ish granularity; re-seen messages are skipped by their unique id.
        return FetchResult(messages, {"after": newest} if newest else {}), secrets

    async def revoke(self, secrets: dict[str, Any]) -> None:
        token = secrets.get("refresh_token") or secrets.get("access_token")
        if token:
            await net.call("POST", REVOKE_URL, data={"token": token})
