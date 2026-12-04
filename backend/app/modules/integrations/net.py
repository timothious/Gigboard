"""The only place that makes outbound HTTP calls. Hosts are allow-listed (AC-INT-15: no scraping of
Fiverr, LinkedIn or Upwork web pages), Retry-After is honoured and failures back off (FR-125)."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

import httpx

from app.modules.integrations.base import UpstreamUnavailable

ALLOWED_HOSTS = frozenset({"accounts.google.com", "oauth2.googleapis.com", "gmail.googleapis.com"})
MAX_ATTEMPTS = 5
BACKOFF_CAP_SECONDS = 3600
TIMEOUT_SECONDS = 20

# Tests replace these to avoid real sockets and real waiting.
transport: httpx.AsyncBaseTransport | None = None
sleep: Callable[[float], Awaitable[None]] = asyncio.sleep


class ForbiddenHost(Exception):
    pass


def _retry_after(response: httpx.Response, attempt: int) -> float:
    header = response.headers.get("Retry-After", "")
    if response.status_code == 429 and header.isdigit():
        return float(min(int(header), BACKOFF_CAP_SECONDS))
    return float(min(2**attempt, BACKOFF_CAP_SECONDS))


async def call(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """Sends the request, retrying 429 and 5xx up to five times. Any other response is returned."""
    if urlparse(url).hostname not in ALLOWED_HOSTS:
        raise ForbiddenHost(url)
    last_status = 0
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT_SECONDS) as client:
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = await client.request(method, url, **kwargs)
            except httpx.TransportError:
                last_status, wait = 0, min(2**attempt, BACKOFF_CAP_SECONDS)
            else:
                if response.status_code != 429 and response.status_code < 500:
                    return response
                last_status, wait = response.status_code, _retry_after(response, attempt)
            if attempt < MAX_ATTEMPTS - 1:
                await sleep(wait)
    raise UpstreamUnavailable(f"The provider kept failing (last status {last_status or 'no response'}).")
