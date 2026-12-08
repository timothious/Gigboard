"""Per-client request limits (API spec §6): 300 requests a minute in general, 10 a minute for the
endpoints that start heavy work. In-process is enough for one backend worker."""

import re
import time
from collections import defaultdict, deque

WINDOW_SECONDS = 60
GENERAL_LIMIT = 300
HEAVY_LIMIT = 10
HEAVY = re.compile(
    r"^/api/v1/(integrations/[^/]+/sync|backups(/upload|/[^/]+/(restore|verify))?|export/full|system/wipe)$"
)
_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def reset() -> None:
    _hits.clear()


def allow(client: str, method: str, path: str) -> bool:
    """Records the request and says whether it is within the limits."""
    buckets = [("general", GENERAL_LIMIT)]
    if method != "GET" and HEAVY.match(path) or path == "/api/v1/export/full":
        buckets.append(("heavy", HEAVY_LIMIT))
    now = time.monotonic()
    for name, limit in buckets:
        hits = _hits[(client, name)]
        while hits and hits[0] <= now - WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            return False
    for name, _ in buckets:
        _hits[(client, name)].append(now)
    return True
