from datetime import UTC, datetime

import httpx
import pytest

from app.core import clock
from app.modules.clients import service as clients_service
from tests.conftest import BASE, platform


async def make_lead(api: httpx.AsyncClient, platform_id: str, **extra: object) -> dict:
    r = await api.post(
        f"{BASE}/leads", json={"title": "Dashboard rebuild", "platform_id": platform_id, **extra}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_lead_defaults_and_activity(api: httpx.AsyncClient, platform_id: str) -> None:
    r = await api.post(
        f"{BASE}/leads",
        json={
            "title": "E-commerce dashboard", "platform_id": platform_id, "company": "Acme Retail",
            "potential_value": {"amount": "4500.00", "currency": "USD"}, "follow_up_date": "2026-12-03",
        },
    )  # fmt: skip
    assert r.status_code == 201
    lead = r.json()
    assert lead["status"] == "new" and lead["potential_value"] == {"amount": "4500.00", "currency": "USD"}
    assert lead["platform"]["code"] == "upwork" and r.headers["ETag"] == '"1"'
    assert r.headers["Location"] == f"/api/v1/leads/{lead['id']}"
    acts = (await api.get(f"{BASE}/leads/{lead['id']}/activities")).json()["items"]
    assert [a["activity_type"] for a in acts] == ["created"]


async def test_lead_validation(api: httpx.AsyncClient, platform_id: str) -> None:
    no_currency = await api.post(
        f"{BASE}/leads", json={"title": "x", "platform_id": platform_id, "potential_value": {"amount": "5"}}
    )
    assert no_currency.status_code == 422
    float_money = await api.post(
        f"{BASE}/leads",
        json={
            "title": "x",
            "platform_id": platform_id,
            "potential_value": {"amount": 5.5, "currency": "USD"},
        },
    )
    assert float_money.status_code == 422
    negative = await api.post(
        f"{BASE}/leads",
        json={
            "title": "x",
            "platform_id": platform_id,
            "potential_value": {"amount": "-1", "currency": "USD"},
        },
    )
    assert negative.status_code == 422
    unknown_currency = await api.post(
        f"{BASE}/leads",
        json={
            "title": "x",
            "platform_id": platform_id,
            "potential_value": {"amount": "1", "currency": "XYZ"},
        },
    )
    assert unknown_currency.status_code == 422
    bad_platform = await api.post(
        f"{BASE}/leads", json={"title": "x", "platform_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert bad_platform.status_code == 422
    assert (
        await api.post(f"{BASE}/leads", json={"title": "x", "platform_id": platform_id, "nope": 1})
    ).status_code == 422


async def test_duplicate_external_id(api: httpx.AsyncClient, platform_id: str) -> None:
    first = await make_lead(api, platform_id, external_id="~01abc")
    r = await api.post(
        f"{BASE}/leads", json={"title": "again", "platform_id": platform_id, "external_id": "~01abc"}
    )
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "duplicate" and err["details"][0]["existing_id"] == first["id"]
    other = await platform(api, "fiverr")
    assert (
        await api.post(f"{BASE}/leads", json={"title": "ok", "platform_id": other, "external_id": "~01abc"})
    ).status_code == 201


async def test_status_change_logged_and_won_is_reserved(api: httpx.AsyncClient, platform_id: str) -> None:
    lead = await make_lead(api, platform_id)
    r = await api.patch(f"{BASE}/leads/{lead['id']}", json={"status": "contacted"})
    assert r.status_code == 200 and r.json()["status"] == "contacted"
    acts = (await api.get(f"{BASE}/leads/{lead['id']}/activities")).json()["items"]
    assert acts[0]["activity_type"] == "status_changed"
    assert acts[0]["changes"]["status"] == {"old": "new", "new": "contacted"}
    assert (await api.patch(f"{BASE}/leads/{lead['id']}", json={"status": "won"})).status_code == 422
    assert (await api.patch(f"{BASE}/leads/{lead['id']}", json={"title": None})).status_code == 422
    # immutable identity fields are not patchable (BR-11)
    assert (await api.patch(f"{BASE}/leads/{lead['id']}", json={"external_id": "x"})).status_code == 422


async def test_if_match_conflict(api: httpx.AsyncClient, platform_id: str) -> None:
    lead = await make_lead(api, platform_id)
    ok = await api.patch(f"{BASE}/leads/{lead['id']}", json={"title": "v2"}, headers={"If-Match": '"1"'})
    assert ok.status_code == 200 and ok.headers["ETag"] == '"2"'
    stale = await api.patch(f"{BASE}/leads/{lead['id']}", json={"title": "v3"}, headers={"If-Match": '"1"'})
    assert (stale.status_code, stale.json()["error"]["code"]) == (409, "version_conflict")


async def test_overdue_followups_use_owner_timezone(
    api: httpx.AsyncClient, platform_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-02 22:00 UTC is already 2026-12-03 in Karachi (UTC+5).
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 2, 22, 0, tzinfo=UTC))
    await api.patch(f"{BASE}/settings", json={"timezone": "Asia/Karachi"})
    past = await make_lead(api, platform_id, title="past", follow_up_date="2026-12-02")
    await make_lead(api, platform_id, title="today", follow_up_date="2026-12-03")
    await make_lead(api, platform_id, title="future", follow_up_date="2026-12-10")
    closed = await make_lead(api, platform_id, title="lost", follow_up_date="2026-11-01")
    await api.patch(f"{BASE}/leads/{closed['id']}", json={"status": "lost", "lost_reason": "budget"})
    r = await api.get(f"{BASE}/leads", params={"overdue": "true"})
    assert [x["id"] for x in r.json()["items"]] == [past["id"]]


async def test_archive_search_sort_and_filters(api: httpx.AsyncClient, platform_id: str) -> None:
    a = await make_lead(
        api, platform_id, title="Acme portal", potential_value={"amount": "100", "currency": "USD"}
    )
    b = await make_lead(
        api,
        platform_id,
        title="Other",
        company="ACME Corp",
        potential_value={"amount": "900", "currency": "USD"},
    )
    await make_lead(api, platform_id, title="Unrelated", potential_value={"amount": "500", "currency": "USD"})
    found = (await api.get(f"{BASE}/leads", params={"q": "acme", "sort": "-potential_value"})).json()
    assert [x["id"] for x in found["items"]] == [b["id"], a["id"]]
    assert (await api.get(f"{BASE}/leads", params={"q": "100%"})).json()["total"] == 0  # wildcard escaped
    assert (await api.get(f"{BASE}/leads", params={"sort": "password"})).status_code == 400
    assert (await api.get(f"{BASE}/leads", params={"potential_value__gte": "400"})).json()["total"] == 2
    assert (await api.get(f"{BASE}/leads", params={"page_size": 101})).status_code == 422

    assert (await api.post(f"{BASE}/leads/{a['id']}/archive")).json()["archived_at"] is not None
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 2
    assert (await api.get(f"{BASE}/leads", params={"include_archived": "true"})).json()["total"] == 3
    assert (await api.post(f"{BASE}/leads/{a['id']}/unarchive")).json()["archived_at"] is None
    assert (await api.get(f"{BASE}/leads")).json()["total"] == 3
    paged = (await api.get(f"{BASE}/leads", params={"page_size": 2, "page": 2})).json()
    assert (paged["total"], paged["total_pages"], len(paged["items"])) == (3, 2, 1)


async def test_convert_is_atomic_and_idempotent(api: httpx.AsyncClient, platform_id: str) -> None:
    lead = await make_lead(
        api,
        platform_id,
        company="Acme Retail",
        contact_name="Maria Lopez",
        contact_email="maria@acme.example",
    )
    r = await api.post(f"{BASE}/leads/{lead['id']}/convert", json={"copy_contact": True})
    assert r.status_code == 201
    out = r.json()
    assert out["lead"]["status"] == "won" and out["lead"]["client_id"] == out["client"]["id"]
    assert out["client"]["name"] == "Acme Retail" and out["client"]["acquisition_platform_id"] == platform_id
    assert out["contact"]["full_name"] == "Maria Lopez" and out["contact"]["is_primary"] is True

    again = await api.post(f"{BASE}/leads/{lead['id']}/convert")
    assert again.status_code == 200 and again.json()["client"]["id"] == out["client"]["id"]
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 1
    timeline = (await api.get(f"{BASE}/clients/{out['client']['id']}/timeline")).json()["items"]
    assert {"created", "status_changed"} <= {a["activity_type"] for a in timeline}
    assert (await api.patch(f"{BASE}/leads/{lead['id']}", json={"status": "new"})).status_code == 409


async def test_convert_rolls_back_when_contact_creation_fails(
    api: httpx.AsyncClient, platform_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    lead = await make_lead(api, platform_id, company="Acme", contact_name="Maria")

    async def boom(*_: object, **__: object) -> None:
        raise RuntimeError("contact insert failed")

    monkeypatch.setattr(clients_service, "add_contact", boom)
    r = await api.post(f"{BASE}/leads/{lead['id']}/convert")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"
    assert "Traceback" not in r.text
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 0
    assert (await api.get(f"{BASE}/leads/{lead['id']}")).json()["status"] == "new"


async def test_client_contacts_primary_and_archive(api: httpx.AsyncClient) -> None:
    client = (
        await api.post(
            f"{BASE}/clients", json={"name": "Acme", "country": "US", "website": "https://acme.example"}
        )
    ).json()
    cid = client["id"]
    first = (
        await api.post(f"{BASE}/clients/{cid}/contacts", json={"full_name": "A", "is_primary": True})
    ).json()
    second = (
        await api.post(f"{BASE}/clients/{cid}/contacts", json={"full_name": "B", "is_primary": True})
    ).json()
    contacts = (await api.get(f"{BASE}/clients/{cid}/contacts")).json()
    assert [(c["full_name"], c["is_primary"]) for c in contacts] == [("B", True), ("A", False)]
    await api.patch(f"/api/v1/contacts/{first['id']}", json={"is_primary": True})
    assert {
        c["full_name"]: c["is_primary"] for c in (await api.get(f"{BASE}/clients/{cid}")).json()["contacts"]
    } == {"A": True, "B": False}
    assert (await api.delete(f"{BASE}/contacts/{second['id']}")).status_code == 204
    assert (await api.patch(f"{BASE}/clients/{cid}", json={"timezone": "Nope/Zone"})).status_code == 422
    assert (
        await api.patch(f"{BASE}/clients/{cid}", json={"website": "javascript:alert(1)"})
    ).status_code == 422

    assert (await api.post(f"{BASE}/clients/{cid}/archive")).json()["archived_at"] is not None
    assert (await api.get(f"{BASE}/clients")).json()["total"] == 0
    assert (await api.get(f"{BASE}/clients/{cid}")).status_code == 200
    assert (await api.get(f"{BASE}/clients/00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_notes_edit_pin_delete(api: httpx.AsyncClient) -> None:
    cid = (await api.post(f"{BASE}/clients", json={"name": "Acme"})).json()["id"]
    note = (
        await api.post(f"{BASE}/clients/{cid}/notes", json={"body": "first call", "note_type": "call"})
    ).json()
    other = (await api.post(f"{BASE}/clients/{cid}/notes", json={"body": "later"})).json()
    edited = (await api.patch(f"{BASE}/notes/{note['id']}", json={"body": "first call (edited)"})).json()
    assert edited["edit_count"] == 1
    pinned = await api.patch(f"{BASE}/notes/{note['id']}", json={"is_pinned": True})
    assert pinned.json()["edit_count"] == 1
    listing = (await api.get(f"{BASE}/clients/{cid}/notes")).json()
    assert [n["id"] for n in listing] == [note["id"], other["id"]]

    timeline = (await api.get(f"{BASE}/clients/{cid}/timeline")).json()["items"]
    body_edit = next(
        a
        for a in timeline
        if a["activity_type"] == "updated" and a["entity_type"] == "note" and "body" in (a["changes"] or {})
    )
    assert body_edit["changes"]["body"]["old"] == "first call"  # original text stays recoverable

    assert (await api.delete(f"{BASE}/notes/{other['id']}")).status_code == 204
    assert len((await api.get(f"{BASE}/clients/{cid}/notes")).json()) == 1
    assert (await api.patch(f"{BASE}/notes/{other['id']}", json={"body": "x"})).status_code == 404
