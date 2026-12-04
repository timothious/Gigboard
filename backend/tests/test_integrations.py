"""Gmail integration, review inbox and CSV import against a fake Google (no real network)."""

import asyncio
import base64
import re
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import text

from app.core import crypto
from app.core.db import engine
from app.modules.integrations import net, sync
from tests.conftest import BASE, make_client, make_project, platform

JOB_URL = "https://www.upwork.com/jobs/~01abcdef0123456789"
LEAD_URL = "https://www.upwork.com/jobs/~01ffffffffffffff01"
PAY_URL = "https://www.upwork.com/contracts/~01aaaaaaaaaaaaaaaa11"
NOW_MS = int(datetime.now(UTC).timestamp() * 1000)


def message(id_: str, sender: str, subject: str, body: str = "") -> dict:
    data = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return {
        "id": id_,
        "threadId": f"t{id_}",
        "internalDate": str(NOW_MS),
        "snippet": body[:120],
        "payload": {
            "headers": [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}],
            "parts": [{"mimeType": "text/plain", "body": {"data": data}}],
        },
    }


UPWORK = "Upwork <donotreply@upwork.com>"
INBOX = [
    message(
        "m1",
        UPWORK,
        'You have a new invitation to interview for "React dashboard rebuild"',
        f"Open {JOB_URL}",
    ),
    message("m2", UPWORK, "New jobs matching your profile", f'"Build a Stripe integration" {LEAD_URL}'),
    message(
        "m3", UPWORK, "Payment received for React dashboard", f"You received a payment of $500.00 {PAY_URL}"
    ),
    message("m4", UPWORK, "New message from Acme", "Hello"),
    message("m5", UPWORK, "Weekly newsletter", "News"),
    message("m6", "", "You have a new order", "no sender"),
]


class FakeGoogle:
    """Answers the few Gmail and OAuth calls the adapter makes, and records every request."""

    def __init__(self) -> None:
        self.messages = list(INBOX)
        self.requests: list[httpx.Request] = []
        self.list_failures: list[httpx.Response] = []  # served first, one per list call
        self.unauthorized = False
        self.sleeps: list[float] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url, path = request.url, request.url.path
        if url.host == "oauth2.googleapis.com" and path == "/token":
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["authorization_code"]:
                return httpx.Response(
                    200, json={"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600}
                )
            return httpx.Response(200, json={"access_token": "at-2", "expires_in": 3600})
        if url.host == "oauth2.googleapis.com" and path == "/revoke":
            return httpx.Response(200, json={})
        if self.unauthorized:
            return httpx.Response(401, json={})
        if path.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": "owner@gmail.example"})
        if path.endswith("/messages"):
            if self.list_failures:
                return self.list_failures.pop(0)
            return httpx.Response(200, json={"messages": [{"id": m["id"]} for m in self.messages]})
        wanted = path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=next(m for m in self.messages if m["id"] == wanted))

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def hosts(self) -> set[str | None]:
        return {r.url.host for r in self.requests}


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr(net, "transport", httpx.MockTransport(fake.handler))
    monkeypatch.setattr(net, "sleep", fake.sleep)
    return fake


async def gmail(api: httpx.AsyncClient) -> dict:
    return next(i for i in (await api.get(f"{BASE}/integrations")).json() if i["provider"] == "gmail")


async def connect(api: httpx.AsyncClient) -> dict:
    integ = await gmail(api)
    r = await api.patch(
        f"{BASE}/integrations/{integ['id']}",
        json={"config": {"client_id": "cid"}, "client_secret": "sekret-value"},
    )
    assert r.status_code == 200, r.text
    url = (await api.post(f"{BASE}/integrations/{integ['id']}/connect")).json()["authorization_url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    # Google's redirect carries no login cookie, so call the callback without the owner's cookies.
    async with httpx.AsyncClient(transport=api._transport, base_url="http://test") as bare:
        cb = await bare.get(f"{BASE}/integrations/gmail/oauth/callback", params={"code": "c", "state": state})
    assert cb.status_code == 307 and cb.headers["location"].endswith("/integrations?connected=gmail"), (
        cb.headers
    )
    return await gmail(api)


async def run_sync(api: httpx.AsyncClient, integ: dict) -> dict:
    r = await api.post(f"{BASE}/integrations/{integ['id']}/sync")
    assert r.status_code == 202, r.text
    await asyncio.gather(*list(sync._tasks))
    return (await api.get(f"{BASE}/integrations/{integ['id']}/sync-logs")).json()["items"][0]


async def proposal(
    api: httpx.AsyncClient, title: str = "React dashboard rebuild", url: str | None = JOB_URL
) -> dict:
    r = await api.post(
        f"{BASE}/proposals",
        json={
            "platform_id": await platform(api, "upwork"),
            "job_title": title,
            "cover_letter": "Hi",
            "status": "submitted",
            "external_url": url,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def pending(api: httpx.AsyncClient, **params: str) -> list[dict]:
    return (await api.get(f"{BASE}/review-inbox", params={"status": "pending", **params})).json()["items"]


def test_credentials_are_encrypted_and_tamper_proof() -> None:
    blob = crypto.encrypt({"refresh_token": "rt-secret"})
    assert b"rt-secret" not in blob and crypto.decrypt(blob) == {"refresh_token": "rt-secret"}
    assert crypto.decrypt(blob[:-1] + bytes([blob[-1] ^ 1])) is None
    assert crypto.decrypt(b"x" * 40) is None


async def test_core_works_with_integrations_off(api: httpx.AsyncClient) -> None:
    integ = await gmail(api)
    assert (integ["status"], integ["connected"], integ["is_enabled"]) == ("disconnected", False, False)
    assert (await api.post(f"{BASE}/integrations/{integ['id']}/sync")).status_code == 409  # AC-INT-01
    assert (
        await api.patch(f"{BASE}/integrations/{integ['id']}", json={"is_enabled": True})
    ).status_code == 409
    await make_project(api)


async def test_secrets_are_never_returned_and_stored_encrypted(api: httpx.AsyncClient) -> None:
    integ = await gmail(api)
    r = await api.patch(
        f"{BASE}/integrations/{integ['id']}",
        json={"config": {"client_id": "cid"}, "client_secret": "sekret-value"},
    )
    assert "sekret-value" not in r.text and r.json()["has_client_secret"] is True
    assert "sekret-value" not in (await api.get(f"{BASE}/integrations")).text
    async with engine.connect() as conn:
        blob = (await conn.execute(text("SELECT credentials_enc FROM integrations"))).scalar_one()
    assert b"sekret-value" not in bytes(blob)
    assert (await api.patch(f"{BASE}/integrations/{integ['id']}", json={"bogus": 1})).status_code == 422
    assert (
        await api.patch(f"{BASE}/integrations/{integ['id']}", json={"auto_accept": {"payment": True}})
    ).status_code == 422


async def test_oauth_requests_only_read_access_and_state_is_single_use(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await gmail(api)
    assert (
        await api.post(f"{BASE}/integrations/{integ['id']}/connect")
    ).status_code == 409  # not configured yet
    await api.patch(
        f"{BASE}/integrations/{integ['id']}", json={"config": {"client_id": "cid"}, "client_secret": "s"}
    )
    url = (await api.post(f"{BASE}/integrations/{integ['id']}/connect")).json()["authorization_url"]
    query = parse_qs(urlparse(url).query)
    assert query["scope"] == ["https://www.googleapis.com/auth/gmail.readonly"]  # AC-INT-10
    assert query["redirect_uri"][0].endswith("/api/v1/integrations/gmail/oauth/callback")
    state = query["state"][0]
    async with httpx.AsyncClient(transport=api._transport, base_url="http://test") as bare:
        bad = await bare.get(
            f"{BASE}/integrations/gmail/oauth/callback", params={"code": "c", "state": "forged"}
        )
        assert "error=bad_request" in bad.headers["location"]
        denied = await bare.get(
            f"{BASE}/integrations/gmail/oauth/callback", params={"error": "access_denied"}
        )
        assert "error=access_denied" in denied.headers["location"]
        ok = await bare.get(f"{BASE}/integrations/gmail/oauth/callback", params={"code": "c", "state": state})
        assert "connected=gmail" in ok.headers["location"]
        again = await bare.get(
            f"{BASE}/integrations/gmail/oauth/callback", params={"code": "c", "state": state}
        )
        assert "error=bad_request" in again.headers["location"]  # the state worked once
    assert (await gmail(api))["status"] == "idle" and (await gmail(api))["connected"] is True
    async with engine.connect() as conn:
        events = (
            (await conn.execute(text("SELECT event FROM audit_log WHERE event LIKE 'integration%'")))
            .scalars()
            .all()
        )
    assert events == ["integration_connected"]


async def test_sync_queues_events_for_review_and_is_idempotent(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await connect(api)
    await proposal(api)
    first = await run_sync(api, integ)
    assert (first["status"], first["items_fetched"], first["items_created"], first["items_failed"]) == (
        "partial",
        6,
        5,
        1,
    )

    inbox = await pending(api)
    assert {(r["target_type"], r["action"]) for r in inbox} == {
        ("proposal", "update"),
        ("lead", "create"),
        ("payment", "create"),
    }
    invite = next(r for r in inbox if r["target_type"] == "proposal")
    assert invite["proposed_data"]["to_status"] == "interviewing" and invite["matched_entity_id"] is not None
    assert invite["source"]["subject"].startswith("You have a new invitation") and invite["confidence"] >= 0.9
    assert invite["match_candidates"][0]["reason"] == "job_url match"

    # BR-10: unreviewed items change nothing and never count.
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 0
    assert (await api.get(f"{BASE}/dashboard/summary")).json()["kpis"]["pending_review"] == 3
    assert (
        await api.get(f"{BASE}/revenue/summary", params={"from": "2020-01-01", "to": "2030-01-01"})
    ).json()["total"] == "0.00"

    async def counts() -> tuple[int, int]:
        async with engine.connect() as conn:
            return (
                (await conn.execute(text("SELECT count(*) FROM email_events"))).scalar_one(),
                (await conn.execute(text("SELECT count(*) FROM pending_records"))).scalar_one(),
            )

    before = await counts()
    second = await run_sync(api, integ)  # AC-INT-02 / AC-INT-03: the same messages again
    assert (second["items_created"], second["items_skipped"], second["status"]) == (0, 6, "success")
    assert await counts() == before == (6, 3)
    assert google.hosts() <= {"oauth2.googleapis.com", "gmail.googleapis.com"}
    assert all(r.method in ("GET", "POST") for r in google.requests)
    assert not any(r.method in ("PUT", "PATCH", "DELETE") for r in google.requests)  # read-only


async def test_accept_applies_through_the_services(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    p = await proposal(api)
    await run_sync(api, integ)
    inbox = {r["target_type"]: r for r in await pending(api)}

    r = await api.post(f"{BASE}/review-inbox/{inbox['proposal']['id']}/accept", json={})
    assert (
        r.status_code == 200
        and r.json()["status"] == "accepted"
        and r.json()["resulting_entity_id"] == p["id"]
    )
    got = (await api.get(f"{BASE}/proposals/{p['id']}")).json()
    assert (got["status"], got["status_source"]) == ("interviewing", "email")  # AC-INT-05
    again = await api.post(f"{BASE}/review-inbox/{inbox['proposal']['id']}/accept", json={})
    assert again.status_code == 200 and again.json()["resulting_entity_id"] == p["id"]  # idempotent
    activities = (await api.get(f"{BASE}/proposals/{p['id']}/activities")).json()["items"]
    assert any(a["activity_type"] == "status_changed" for a in activities)

    lead = await api.post(
        f"{BASE}/review-inbox/{inbox['lead']['id']}/accept", json={"overrides": {"title": "Stripe work"}}
    )
    assert lead.status_code == 200
    leads = (await api.get(f"{BASE}/leads")).json()
    assert leads["total"] == 1 and leads["items"][0]["title"] == "Stripe work"
    assert leads["items"][0]["external_id"] == "~01ffffffffffffff01"  # FR-124
    patch = await api.patch(f"{BASE}/leads/{leads['items'][0]['id']}", json={"external_id": "x"})
    assert patch.status_code == 422  # AC-INT-06

    needs_target = await api.post(f"{BASE}/review-inbox/{inbox['payment']['id']}/accept", json={})
    assert needs_target.status_code == 422  # a payment needs a project, invoice or client
    project = await make_project(api, await make_client(api))
    paid = await api.post(
        f"{BASE}/review-inbox/{inbox['payment']['id']}/accept",
        json={"overrides": {"project_id": project["id"]}},
    )
    assert paid.status_code == 200
    total = (
        await api.get(f"{BASE}/revenue/summary", params={"from": "2020-01-01", "to": "2100-01-01"})
    ).json()["total"]
    assert total == "500.00"
    assert await pending(api) == []


async def test_reject_and_ignore_leave_business_data_alone(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await connect(api)
    p = await proposal(api)
    await run_sync(api, integ)
    inbox = {r["target_type"]: r for r in await pending(api)}
    assert (await api.post(f"{BASE}/review-inbox/{inbox['proposal']['id']}/reject")).json()[
        "status"
    ] == "rejected"
    assert (await api.post(f"{BASE}/review-inbox/{inbox['lead']['id']}/ignore")).json()["status"] == "ignored"
    assert (
        await api.post(f"{BASE}/review-inbox/{inbox['proposal']['id']}/accept", json={})
    ).status_code == 409
    assert (await api.get(f"{BASE}/proposals/{p['id']}")).json()["status"] == "submitted"
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 0
    bulk = await api.post(
        f"{BASE}/review-inbox/bulk", json={"ids": [inbox["payment"]["id"]], "action": "reject"}
    )
    assert bulk.json() == {"done": 1, "failed": []}


async def test_unmatched_event_needs_the_owner_to_choose(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    p = await proposal(api, title="Totally unrelated job", url=None)
    await run_sync(api, integ)
    invite = next(r for r in await pending(api) if r["target_type"] == "proposal")
    assert invite["matched_entity_id"] is None  # never auto-linked below the threshold (FR-133)
    assert (await api.post(f"{BASE}/review-inbox/{invite['id']}/accept", json={})).status_code == 422
    bulk = await api.post(f"{BASE}/review-inbox/bulk", json={"ids": [invite["id"]], "action": "accept"})
    assert bulk.json()["failed"] == [invite["id"]]
    ok = await api.post(f"{BASE}/review-inbox/{invite['id']}/accept", json={"link_to_id": p["id"]})
    assert ok.status_code == 200
    assert (await api.get(f"{BASE}/proposals/{p['id']}")).json()["status"] == "interviewing"


async def test_auto_accept_only_for_sure_matches(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    p = await proposal(api)
    r = await api.patch(f"{BASE}/integrations/{integ['id']}", json={"auto_accept": {"invite": True}})
    assert r.status_code == 200
    await run_sync(api, integ)
    assert (await api.get(f"{BASE}/proposals/{p['id']}")).json()["status"] == "interviewing"
    assert {r["target_type"] for r in await pending(api)} == {"lead", "payment"}  # not enabled for these


async def test_retry_after_is_respected_and_five_failures_pause(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await connect(api)
    google.list_failures = [httpx.Response(429, headers={"Retry-After": "10"})]
    ok = await run_sync(api, integ)
    assert google.sleeps == [10.0] and ok["status"] in (
        "success",
        "partial",
    )  # AC-INT-07: waited before retrying

    google.sleeps.clear()
    google.list_failures = [httpx.Response(503) for _ in range(5)]
    failed = await run_sync(api, integ)
    assert failed["status"] == "failed" and google.sleeps == [1.0, 2.0, 4.0, 8.0]  # exponential backoff
    paused = await gmail(api)
    assert (
        paused["status"] == "failed"
        and paused["paused_until"] is not None
        and paused["consecutive_failures"] == 1
    )
    assert (await api.post(f"{BASE}/integrations/{integ['id']}/sync")).status_code == 409  # "paused"
    assert (await api.get(f"{BASE}/leads")).status_code == 200  # the rest of the app is unaffected


async def test_revoked_access_needs_reauth(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    google.unauthorized = True
    log = await run_sync(api, integ)
    assert log["status"] == "failed" and "Connect Gmail again" in log["error_message"]
    assert (await gmail(api))["status"] == "needs_reauth"  # AC-INT-08
    test = (await api.post(f"{BASE}/integrations/{integ['id']}/test")).json()
    assert test["ok"] is False


async def test_connection_test_reports_the_account(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    assert (await api.post(f"{BASE}/integrations/{integ['id']}/test")).json() == {
        "ok": True,
        "detail": "Connected as owner@gmail.example",
    }


async def test_malformed_messages_are_parked_after_three_failures(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await connect(api)
    await run_sync(api, integ)
    events = (await api.get(f"{BASE}/email-events", params={"processing_status": "new"})).json()["items"]
    assert (
        len(events) == 1 and events[0]["event_type"] == "unknown" and events[0]["error_count"] == 1
    )  # AC-INT-09
    for expected in (2, 3):
        again = (await api.post(f"{BASE}/email-events/{events[0]['id']}/reprocess")).json()
        assert again["error_count"] == expected
    assert again["processing_status"] == "failed"  # parked; later messages were never blocked
    assert (await api.get(f"{BASE}/email-events")).json()["total"] == 6


async def test_disconnect_deletes_tokens_and_optionally_payloads(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    integ = await connect(api)
    await run_sync(api, integ)
    r = await api.post(f"{BASE}/integrations/{integ['id']}/disconnect", json={})
    assert r.json()["status"] == "disconnected" and r.json()["connected"] is False
    assert any(req.url.path == "/revoke" for req in google.requests)
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT credentials_enc FROM integrations"))
        ).scalar_one() is None  # AC-INT-13
        assert (await conn.execute(text("SELECT count(*) FROM email_events"))).scalar_one() == 6
    integ = await connect(api)
    await api.post(f"{BASE}/integrations/{integ['id']}/disconnect", json={"delete_payloads": True})
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM email_events"))).scalar_one() == 0
        assert (await conn.execute(text("SELECT count(*) FROM pending_records"))).scalar_one() == 0
        events = (
            (await conn.execute(text("SELECT event FROM audit_log WHERE event LIKE 'integration%'")))
            .scalars()
            .all()
        )
    assert "integration_disconnected" in events


async def test_only_allow_listed_hosts_are_ever_contacted(google: FakeGoogle) -> None:
    for url in (
        "https://www.fiverr.com/orders/1",
        "https://www.upwork.com/jobs/~01",
        "https://www.linkedin.com/in/x",
    ):
        with pytest.raises(net.ForbiddenHost):
            await net.call("GET", url)  # AC-INT-15: no scraping of platform pages
    assert google.requests == []
    assert {"accounts.google.com", "oauth2.googleapis.com", "gmail.googleapis.com"} == net.ALLOWED_HOSTS
    assert not re.search(r"(fiverr|linkedin|upwork)\.com", " ".join(net.ALLOWED_HOSTS))


async def test_scheduler_syncs_only_what_is_due(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    integ = await connect(api)
    await api.patch(
        f"{BASE}/integrations/{integ['id']}", json={"is_enabled": True, "sync_interval_minutes": 5}
    )
    await sync.poll_due()
    logs = (await api.get(f"{BASE}/integrations/{integ['id']}/sync-logs")).json()
    assert logs["total"] == 1 and logs["items"][0]["trigger"] == "schedule"
    await sync.poll_due()  # the interval has not passed yet
    assert (await api.get(f"{BASE}/integrations/{integ['id']}/sync-logs")).json()["total"] == 1


async def test_stuck_running_integration_is_reset_on_start(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await connect(api)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE integrations SET status = 'running'"))
    await sync.reset_stuck()
    assert (await gmail(api))["status"] == "idle"
