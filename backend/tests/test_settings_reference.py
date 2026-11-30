import httpx

from tests.conftest import BASE


async def test_settings_defaults_patch_and_activity(api: httpx.AsyncClient) -> None:
    defaults = (await api.get(f"{BASE}/settings")).json()
    assert defaults["base_currency"] == "USD" and defaults["proposal_ttl_days"] == 30

    r = await api.patch(f"{BASE}/settings", json={"theme": "dark", "timezone": "Asia/Karachi"})
    assert r.status_code == 200 and r.json()["theme"] == "dark"
    assert (await api.get(f"{BASE}/auth/me")).json()["settings"]["timezone"] == "Asia/Karachi"

    acts = (await api.get(f"{BASE}/activities", params={"entity_type__in": "setting"})).json()["items"]
    assert acts[0]["changes"]["theme"] == {"old": "system", "new": "dark"}


async def test_settings_validation(api: httpx.AsyncClient) -> None:
    for body in ({"timezone": "Mars/Base"}, {"theme": "neon"}, {"unknown": 1}, {"proposal_ttl_days": 0}):
        assert (await api.patch(f"{BASE}/settings", json=body)).status_code == 422, body
    disabled = await api.patch(f"{BASE}/currencies/PKR", json={"is_enabled": False})
    assert disabled.status_code == 200
    r = await api.patch(f"{BASE}/settings", json={"base_currency": "PKR"})
    assert r.status_code == 422


async def test_business_profile_roundtrip(api: httpx.AsyncClient) -> None:
    assert (await api.get(f"{BASE}/settings/business-profile")).json()["invoice_prefix"] == "INV"
    body = {"name": "Acme Freelance", "invoice_prefix": "AF", "invoice_next_seq": 5}
    saved = await api.put(f"{BASE}/settings/business-profile", json=body)
    assert saved.status_code == 200
    assert (await api.get(f"{BASE}/settings/business-profile")).json()["name"] == "Acme Freelance"
    assert (await api.put(f"{BASE}/settings/business-profile", json={"bogus": 1})).status_code == 422


async def test_platform_crud_and_protections(api: httpx.AsyncClient) -> None:
    created = await api.post(
        f"{BASE}/platforms", json={"code": "toptal", "name": "Toptal", "kind": "marketplace"}
    )
    assert created.status_code == 201
    pid = created.json()["id"]
    assert (
        await api.post(f"{BASE}/platforms", json={"code": "toptal", "name": "Dup", "kind": "other"})
    ).status_code == 409
    patched = await api.patch(f"{BASE}/platforms/{pid}", json={"is_active": False, "fee_percent": "7.50"})
    assert patched.json()["is_active"] is False and patched.json()["fee_percent"] == "7.50"
    assert (await api.patch(f"{BASE}/platforms/{pid}", json={"fee_percent": "101"})).status_code == 422

    system = next(p for p in (await api.get(f"{BASE}/platforms")).json() if p["code"] == "upwork")
    assert (await api.delete(f"{BASE}/platforms/{system['id']}")).status_code == 409

    # BR-21: a platform in use cannot be deleted.
    lead = await api.post(f"{BASE}/leads", json={"title": "L", "platform_id": pid})
    assert lead.status_code == 201
    assert (await api.delete(f"{BASE}/platforms/{pid}")).status_code == 409
    await api.post(f"{BASE}/leads/{lead.json()['id']}/archive")
    assert (
        await api.delete(f"{BASE}/platforms/{pid}")
    ).status_code == 409  # archived rows still reference it


async def test_categories_and_tags(api: httpx.AsyncClient) -> None:
    assert len((await api.get(f"{BASE}/expense-categories")).json()) == 8
    sc = await api.post(f"{BASE}/service-categories", json={"name": "Translation"})
    assert sc.status_code == 201
    assert (await api.post(f"{BASE}/service-categories", json={"name": "translation"})).status_code == 409
    child = await api.post(
        f"{BASE}/service-categories", json={"name": "Subtitles", "parent_id": sc.json()["id"]}
    )
    assert child.status_code == 201
    assert (
        await api.patch(f"{BASE}/service-categories/{sc.json()['id']}", json={"parent_id": sc.json()["id"]})
    ).status_code == 422
    assert (await api.delete(f"{BASE}/service-categories/{sc.json()['id']}")).status_code == 409

    tag = (await api.post(f"{BASE}/tags", json={"name": "Priority", "color": "#ff0000"})).json()
    assert (await api.post(f"{BASE}/tags", json={"name": "priority"})).status_code == 409
    client = (await api.post(f"{BASE}/clients", json={"name": "Acme"})).json()
    put = await api.put(f"{BASE}/clients/{client['id']}/tags", json={"tag_ids": [tag["id"]]})
    assert [t["name"] for t in put.json()] == ["Priority"]
    bad = await api.put(
        f"{BASE}/clients/{client['id']}/tags", json={"tag_ids": ["00000000-0000-0000-0000-000000000000"]}
    )
    assert bad.status_code == 422
    assert (await api.put(f"{BASE}/widgets/{client['id']}/tags", json={"tag_ids": []})).status_code == 404
    assert (await api.delete(f"{BASE}/tags/{tag['id']}")).status_code == 204  # cascades taggings


async def test_currencies_and_exchange_rates(api: httpx.AsyncClient) -> None:
    codes = {c["code"] for c in (await api.get(f"{BASE}/currencies")).json()}
    assert codes == {"USD", "EUR", "GBP", "PKR"}
    assert (await api.patch(f"{BASE}/currencies/USD", json={"is_enabled": False})).status_code == 409  # base

    body = {"from_currency": "EUR", "to_currency": "USD", "rate": "1.10000000", "rate_date": "2026-11-01"}
    assert (await api.post(f"{BASE}/exchange-rates", json=body)).status_code == 201
    assert (await api.post(f"{BASE}/exchange-rates", json=body)).status_code == 409
    await api.post(f"{BASE}/exchange-rates", json={**body, "rate": "1.20", "rate_date": "2026-11-20"})
    assert (await api.post(f"{BASE}/exchange-rates", json={**body, "to_currency": "EUR"})).status_code == 422

    s = (
        await api.get(
            f"{BASE}/exchange-rates/suggest", params={"from": "EUR", "to": "USD", "date": "2026-11-10"}
        )
    ).json()
    assert (s["rate"], s["rate_date"]) == ("1.10000000", "2026-11-01")
    none = (await api.get(f"{BASE}/exchange-rates/suggest", params={"from": "GBP", "to": "USD"})).json()
    assert none["rate"] is None
    listing = (await api.get(f"{BASE}/exchange-rates")).json()
    assert listing["total"] == 2 and listing["items"][0]["rate_date"] == "2026-11-20"
