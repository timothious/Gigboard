"""What an integration adapter looks like (FR-137). An adapter talks to one provider and turns its data
into RawMessage objects; everything after that (parsing, matching, the review inbox) is shared."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol


class AdapterError(Exception):
    """The provider could not be used; the message is safe to show to the owner."""


class NeedsReauth(AdapterError):
    """The stored credentials are revoked or expired; the owner must connect again (AC-INT-08)."""


class UpstreamUnavailable(AdapterError):
    """The provider kept failing after retries; the integration pauses for a while (AC-INT-07)."""


@dataclass(frozen=True)
class RawMessage:
    provider_message_id: str
    thread_id: str | None
    received_at: datetime
    from_address: str
    subject: str
    snippet: str
    body: str


@dataclass(frozen=True)
class FetchResult:
    messages: list[RawMessage]
    cursor: dict[str, Any]


class Adapter(Protocol):
    provider: str
    title: str

    def authorization_url(self, config: dict[str, Any], redirect_uri: str, state: str) -> str: ...

    async def exchange_code(
        self, config: dict[str, Any], secrets: dict[str, Any], redirect_uri: str, code: str
    ) -> dict[str, Any]:
        """Returns the secrets to store: the client secret plus the tokens."""
        ...

    async def check(self, config: dict[str, Any], secrets: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """A harmless call that proves the credentials work: a description and the refreshed secrets."""
        ...

    async def fetch(
        self, config: dict[str, Any], secrets: dict[str, Any], cursor: dict[str, Any] | None
    ) -> tuple[FetchResult, dict[str, Any]]:
        """New messages since the cursor, and the (possibly refreshed) secrets."""
        ...

    async def revoke(self, secrets: dict[str, Any]) -> None: ...
