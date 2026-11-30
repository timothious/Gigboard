from datetime import UTC, datetime, timedelta
from itertools import product

import httpx
import pytest
from sqlalchemy import text

from app.core import clock
from app.core.db import SessionLocal, engine
from app.modules.proposals import service as proposals_service
from app.modules.proposals.transitions import ALLOWED, STATUSES
from tests.conftest import BASE, platform


async def make_proposal(api: httpx.AsyncClient, platform_id: str, **extra: object) -> dict:
    body = {
        "platform_id": platform_id, "job_title": "React dashboard", "cover_letter": "Hi, I read your brief.",
        "proposed_amount": {"amount": "1800.00", "currency": "USD"}, **extra,
    }  # fmt: skip
    r = await api.post(f"{BASE}/proposals", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def move(api: httpx.AsyncClient, pid: str, to: str, **extra: object) -> httpx.Response:
    return await api.post(f"{BASE}/proposals/{pid}/status", json={"to_status": to, **extra})


async def test_create_makes_version_one_and_submitted_flow(api: httpx.AsyncClient, platform_id: str) -> None:
    draft = await make_proposal(api, platform_id)
    assert draft["status"] == "draft" and draft["current_version"] == 1 and draft["submitted_at"] is None
    assert draft["proposed_amount"] == {"amount": "1800.00", "currency": "USD"}

    sent = await make_proposal(api, platform_id, status="submitted", external_id="~01abc")
    assert (
        sent["status"] == "submitted" and sent["expires_at"] is not None and sent["status_source"] == "manual"
    )
    detail = (await api.get(f"{BASE}/proposals/{sent['id']}")).json()
    assert detail["current"]["version_no"] == 1 and detail["current"]["submitted"] is True
    assert detail["events"][0]["to_status"] == "submitted"

    dup = await api.post(
        f"{BASE}/proposals",
        json={"platform_id": platform_id, "job_title": "x", "cover_letter": "y", "external_id": "~01abc"},
    )
    assert dup.status_code == 409 and dup.json()["error"]["details"][0]["existing_id"] == sent["id"]


async def test_create_validation(api: httpx.AsyncClient, platform_id: str) -> None:
    base = {"platform_id": platform_id, "job_title": "t", "cover_letter": "c"}
    cases = [
        {"pricing_type": "hourly"},  # hourly needs a rate
        {"submitted_at": "2026-11-01T10:00:00Z"},  # a draft cannot have a submitted date
        {"proposed_amount": {"amount": "10", "currency": "USD"}, "currency": "EUR"},
        {"status": "accepted"},
        {"cover_letter": ""},
        {"submitted_at": "2026-11-01T10:00:00"},  # naive datetime
    ]
    for extra in cases:
        r = await api.post(f"{BASE}/proposals", json={**base, **extra})
        assert r.status_code == 422, extra
    ok = await api.post(f"{BASE}/proposals", json={**base, "pricing_type": "hourly", "hourly_rate": "45.00"})
    assert ok.status_code == 201 and ok.json()["currency"] == "USD"


async def test_versions_are_immutable(api: httpx.AsyncClient, platform_id: str) -> None:
    p = await make_proposal(api, platform_id, status="submitted")
    r = await api.post(
        f"{BASE}/proposals/{p['id']}/versions",
        json={
            "cover_letter": "Revised letter",
            "amount": {"amount": "2000.00", "currency": "USD"},
            "change_note": "price up",
        },
    )
    assert r.status_code == 201 and r.json()["version_no"] == 2 and r.json()["submitted"] is True
    versions = (await api.get(f"{BASE}/proposals/{p['id']}/versions")).json()
    assert [v["version_no"] for v in versions] == [2, 1]
    v1 = (await api.get(f"{BASE}/proposals/{p['id']}/versions/1")).json()
    assert v1["cover_letter"] == "Hi, I read your brief." and v1["amount"] == "1800.00"
    current = (await api.get(f"{BASE}/proposals/{p['id']}")).json()
    assert current["current_version"] == 2 and current["proposed_amount"]["amount"] == "2000.00"
    assert (await api.get(f"{BASE}/proposals/{p['id']}/versions/9")).status_code == 404

    # AC-PRO-02: the database itself rejects edits to version content.
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="immutable"):
            await conn.execute(
                text("UPDATE proposal_versions SET cover_letter = 'hacked' WHERE version_no = 1")
            )


async def test_every_transition_pair_through_the_api(api: httpx.AsyncClient, platform_id: str) -> None:
    """AC-PRO-03: allowed pairs succeed and write an event with its source; others are 409."""
    walk_to = {  # shortest legal path from a fresh submitted proposal to each source status
        "submitted": [], "viewed": ["viewed"], "interviewing": ["interviewing"],
        "negotiating": ["negotiating"], "accepted": ["accepted"], "rejected": ["rejected"],
        "withdrawn": ["withdrawn"], "expired": ["expired"],
    }  # fmt: skip
    for source, target in product(walk_to, STATUSES):
        p = await make_proposal(api, platform_id, status="submitted")
        for step in walk_to[source]:
            assert (await move(api, p["id"], step)).status_code == 200
        r = await move(api, p["id"], target, reason="n/a")
        if target in ALLOWED[source]:
            assert r.status_code == 200, (source, target)
            assert r.json()["event"]["from_status"] == source and r.json()["event"]["source"] == "manual"
        else:
            assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_transition", (
                source,
                target,
            )
            assert r.json()["error"]["details"][0]["allowed"] == sorted(ALLOWED[source])


async def test_draft_must_be_submitted_and_sets_submitted_flag(
    api: httpx.AsyncClient, platform_id: str
) -> None:
    p = await make_proposal(api, platform_id)
    assert (await move(api, p["id"], "viewed")).status_code == 409
    assert (
        await api.post(f"{BASE}/proposals/{p['id']}/events", json={"event_type": "note"})
    ).status_code == 409
    r = await move(api, p["id"], "submitted", occurred_at="2026-11-25T18:05:00Z")
    assert r.status_code == 200
    detail = (await api.get(f"{BASE}/proposals/{p['id']}")).json()
    assert detail["submitted_at"] == "2026-11-25T18:05:00Z" and detail["current"]["submitted"] is True


async def test_close_reason_reopen_and_events(api: httpx.AsyncClient, platform_id: str) -> None:
    p = await make_proposal(api, platform_id, status="submitted")
    await move(api, p["id"], "interviewing", notes="30-min call Friday")
    iv = await api.post(
        f"{BASE}/proposals/{p['id']}/events",
        json={"event_type": "interview", "occurred_at": "2026-12-04T15:00:00Z",
              "details": {"channel": "zoom"}, "notes": "intro call"},
    )  # fmt: skip
    assert iv.status_code == 201 and iv.json()["details"] == {"channel": "zoom"}
    neg = await api.post(
        f"{BASE}/proposals/{p['id']}/events",
        json={
            "event_type": "negotiation",
            "amount": {"amount": "1500.00", "currency": "USD"},
            "notes": "counter",
        },
    )
    assert neg.json()["amount"] == "1500.00"
    assert (
        await api.post(f"{BASE}/proposals/{p['id']}/events", json={"event_type": "status_change"})
    ).status_code == 422

    await move(api, p["id"], "rejected", reason="Budget cut")
    assert (await api.get(f"{BASE}/proposals/{p['id']}")).json()["closed_reason"] == "Budget cut"
    assert (
        await api.post(
            f"{BASE}/proposals/{p['id']}/reopen", json={"to_status": "negotiating", "notes": "they came back"}
        )
    ).status_code == 200
    reopened = (await api.get(f"{BASE}/proposals/{p['id']}")).json()
    assert reopened["status"] == "negotiating" and reopened["closed_reason"] is None
    assert (await api.post(f"{BASE}/proposals/{p['id']}/reopen")).status_code == 409  # not terminal any more
    kinds = [e["event_type"] for e in (await api.get(f"{BASE}/proposals/{p['id']}/events")).json()]
    assert kinds.count("reopened") == 1 and "interview" in kinds and "negotiation" in kinds


async def test_expiry_job_only_touches_waiting_proposals(
    api: httpx.AsyncClient, platform_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-PRO-04: system expiry for submitted/viewed after the TTL; reversible by the user."""
    stale = await make_proposal(api, platform_id, status="submitted")
    viewed = await make_proposal(api, platform_id, status="submitted")
    await move(api, viewed["id"], "viewed")
    interviewing = await make_proposal(api, platform_id, status="submitted")
    await move(api, interviewing["id"], "interviewing")
    fresh = await make_proposal(api, platform_id, status="submitted")
    async with engine.begin() as conn:  # age three of them past their expiry
        await conn.execute(
            text("UPDATE proposals SET expires_at = now() - interval '1 day' WHERE id = ANY(:ids)"),
            {"ids": [stale["id"], viewed["id"], interviewing["id"]]},
        )
    async with SessionLocal() as session:
        assert await proposals_service.expire_stale(session) == 2
    states = {
        x["id"]: (await api.get(f"{BASE}/proposals/{x['id']}")).json()
        for x in (stale, viewed, interviewing, fresh)
    }
    assert states[stale["id"]]["status"] == "expired" and states[stale["id"]]["status_source"] == "system"
    assert states[viewed["id"]]["status"] == "expired"
    assert states[interviewing["id"]]["status"] == "interviewing"
    assert states[fresh["id"]]["status"] == "submitted"
    act = (await api.get(f"{BASE}/proposals/{stale['id']}/activities")).json()["items"][0]
    assert act["actor"] == "system"

    assert (await api.post(f"{BASE}/proposals/{stale['id']}/reopen")).status_code == 200
    assert (await move(api, viewed["id"], "accepted")).status_code == 200  # new evidence revives it
    monkeypatch.setattr(clock, "now", lambda: datetime.now(UTC) + timedelta(days=31))
    async with SessionLocal() as session:
        assert await proposals_service.expire_stale(session) == 2  # the reopened and the fresh one


async def test_ttl_setting_drives_expires_at(api: httpx.AsyncClient, platform_id: str) -> None:
    await api.patch(f"{BASE}/settings", json={"proposal_ttl_days": 10})
    p = await make_proposal(api, platform_id, status="submitted", submitted_at="2026-11-25T18:05:00Z")
    assert p["expires_at"] == "2026-12-05T18:05:00Z"


async def test_duplicate_creates_clean_draft(api: httpx.AsyncClient, platform_id: str) -> None:
    p = await make_proposal(
        api, platform_id, status="submitted", external_id="~01abc", job_url="https://x.example/job"
    )
    r = await api.post(f"{BASE}/proposals/{p['id']}/duplicate")
    assert r.status_code == 201
    copy = r.json()
    assert copy["status"] == "draft" and copy["external_id"] is None and copy["id"] != p["id"]
    assert copy["job_url"] == "https://x.example/job" and copy["proposed_amount"]["amount"] == "1800.00"
    assert (await api.get(f"{BASE}/proposals/{copy['id']}/versions/1")).json()[
        "cover_letter"
    ] == "Hi, I read your brief."


async def test_list_filters_search_and_archive(api: httpx.AsyncClient, platform_id: str) -> None:
    fiverr = await platform(api, "fiverr")
    a = await make_proposal(api, platform_id, job_title="React dashboard", status="submitted")
    b = await make_proposal(
        api,
        fiverr,
        job_title="Logo design",
        cover_letter="I love branding work",
        job_description="Need a logo",
    )
    c = await make_proposal(
        api, platform_id, job_title="API", proposed_amount={"amount": "500.00", "currency": "USD"}
    )
    await move(api, a["id"], "viewed")

    def ids(r: httpx.Response) -> set[str]:
        return {x["id"] for x in r.json()["items"]}

    assert ids(await api.get(f"{BASE}/proposals", params={"status__in": "viewed,draft"})) == {
        a["id"],
        b["id"],
        c["id"],
    }
    assert ids(await api.get(f"{BASE}/proposals", params={"status__in": "viewed"})) == {a["id"]}
    assert ids(await api.get(f"{BASE}/proposals", params={"platform_id": fiverr})) == {b["id"]}
    assert ids(await api.get(f"{BASE}/proposals", params={"q": "logo"})) == {b["id"]}
    assert ids(await api.get(f"{BASE}/proposals", params={"q": "BRANDING"})) == {b["id"]}  # cover letter text
    assert ids(await api.get(f"{BASE}/proposals", params={"proposed_amount__lte": "600"})) == {c["id"]}
    assert ids(await api.get(f"{BASE}/proposals", params={"submitted_at__gte": "2020-01-01T00:00:00Z"})) == {
        a["id"]
    }
    page = (await api.get(f"{BASE}/proposals", params={"sort": "job_title", "page_size": 2})).json()
    assert [x["job_title"] for x in page["items"]] == ["API", "Logo design"] and page["total"] == 3

    await api.post(f"{BASE}/proposals/{c['id']}/archive")
    assert (await api.get(f"{BASE}/proposals")).json()["total"] == 2
    assert (await api.get(f"{BASE}/proposals", params={"include_archived": "true"})).json()["total"] == 3


async def test_conversion_analytics(api: httpx.AsyncClient, platform_id: str) -> None:
    """AC-PRO-08: 10 submitted, 4 reached viewed, 3 interviewing, 2 accepted -> 40/30/20 %."""
    fiverr = await platform(api, "fiverr")
    plan = (
        [("accepted", platform_id)] * 2
        + [("interviewing", platform_id)]
        + [("viewed", fiverr)]
        + [("submitted", fiverr)] * 6
    )
    for target, plat in plan:
        p = await make_proposal(api, plat, status="submitted")
        if target in ("interviewing", "accepted"):
            await move(api, p["id"], "interviewing")
        if target == "accepted":
            await move(api, p["id"], "accepted")
        if target == "viewed":
            await move(api, p["id"], "viewed")
    await make_proposal(api, platform_id)  # drafts never count

    r = (await api.get(f"{BASE}/proposals/analytics/conversion", params={"group_by": "platform"})).json()
    t = r["totals"]
    assert (t["submitted"], t["viewed"], t["interviewing"], t["accepted"]) == (10, 4, 3, 2)
    assert (t["viewed_rate"], t["interview_rate"], t["accepted_rate"]) == (0.4, 0.3, 0.2)
    by_key = {g["key"]: g for g in r["groups"]}
    assert by_key["upwork"]["submitted"] == 3 and by_key["fiverr"]["submitted"] == 7
    assert sum(g["submitted"] for g in r["groups"]) == t["submitted"]
    assert r["viewed_rate_note"] == "partially manual data" and "accepted / submitted" in r["formula"]
    month = (await api.get(f"{BASE}/proposals/analytics/conversion", params={"group_by": "month"})).json()
    assert len(month["groups"]) == 1 and month["groups"][0]["submitted"] == 10
    cat = (await api.get(f"{BASE}/proposals/analytics/conversion", params={"group_by": "category"})).json()
    assert cat["groups"][0]["key"] == "uncategorized"
    assert (
        await api.get(f"{BASE}/proposals/analytics/conversion", params={"group_by": "x"})
    ).status_code == 422
    future = (await api.get(f"{BASE}/proposals/analytics/conversion", params={"from": "2999-01-01"})).json()
    assert future["totals"]["submitted"] == 0 and future["groups"] == []


async def test_patch_rules(api: httpx.AsyncClient, platform_id: str) -> None:
    p = await make_proposal(api, platform_id)
    r = await api.patch(f"{BASE}/proposals/{p['id']}", json={"job_title": "Renamed", "connects_used": 6})
    assert r.status_code == 200 and r.json()["job_title"] == "Renamed" and r.headers["ETag"] == '"2"'
    for body in (
        {"status": "accepted"},
        {"cover_letter": "x"},
        {"external_id": "z"},
        {"platform_id": platform_id},
    ):
        assert (await api.patch(f"{BASE}/proposals/{p['id']}", json=body)).status_code == 422, body
    assert (
        await api.patch(f"{BASE}/proposals/{p['id']}", json={"pricing_type": "hourly"})
    ).status_code == 422
    stale = await api.patch(
        f"{BASE}/proposals/{p['id']}", json={"job_title": "n"}, headers={"If-Match": '"1"'}
    )
    assert stale.status_code == 409
