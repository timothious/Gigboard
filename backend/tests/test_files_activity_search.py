import httpx
import pytest
from sqlalchemy import text

from app.core.config import get_config
from app.core.db import engine
from tests.conftest import BASE

PDF = b"%PDF-1.7\n" + b"0" * 1000


async def client_id(api: httpx.AsyncClient) -> str:
    return (await api.post(f"{BASE}/clients", json={"name": "Acme"})).json()["id"]


async def upload(api: httpx.AsyncClient, cid: str, name: str, data: bytes) -> httpx.Response:
    return await api.post(f"{BASE}/clients/{cid}/attachments", files={"file": (name, data)})


async def test_upload_download_and_headers(api: httpx.AsyncClient, anon: httpx.AsyncClient) -> None:
    cid = await client_id(api)
    r = await upload(api, cid, "../../brief.pdf", PDF)
    assert r.status_code == 201
    att = r.json()
    assert (
        att["original_name"] == "brief.pdf"
        and att["mime_type"] == "application/pdf"
        and att["size_bytes"] == len(PDF)
    )

    dl = await api.get(f"{BASE}/attachments/{att['id']}/download")
    assert dl.status_code == 200 and dl.content == PDF
    assert dl.headers["content-disposition"].startswith("attachment")
    assert dl.headers["x-content-type-options"] == "nosniff"
    listing = (await api.get(f"{BASE}/clients/{cid}/attachments")).json()
    assert [a["id"] for a in listing] == [att["id"]]

    # AC-PRJ-05 style: downloads need authentication
    async with httpx.AsyncClient(transport=anon._transport, base_url="http://test") as stranger:
        assert (await stranger.get(f"{BASE}/attachments/{att['id']}/download")).status_code == 401


async def test_identical_content_shares_one_file(api: httpx.AsyncClient) -> None:
    cid = await client_id(api)
    first = (await upload(api, cid, "a.pdf", PDF)).json()
    second = (await upload(api, cid, "b.pdf", PDF)).json()
    assert first["sha256"] == second["sha256"] and first["id"] != second["id"]
    files = [p for p in get_config().files_dir.rglob(first["sha256"]) if p.is_file()]
    assert len(files) == 1
    assert (await api.delete(f"{BASE}/attachments/{first['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/attachments/{first['id']}")).status_code == 404
    assert (await api.get(f"{BASE}/attachments/{second['id']}/download")).status_code == 200


async def test_rejects_bad_uploads(api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    cid = await client_id(api)
    exe = await upload(api, cid, "setup.exe", b"MZ\x90\x00" + b"0" * 100)
    assert exe.status_code == 415
    disguised = await upload(api, cid, "report.pdf", b"MZ\x90\x00" + b"0" * 100)
    assert disguised.status_code == 415
    mismatch = await upload(api, cid, "photo.png", PDF)
    assert mismatch.status_code == 415
    script = await upload(api, cid, "notes.txt", b"#!/bin/sh\nrm -rf /\n")
    assert script.status_code == 415
    binary_txt = await upload(api, cid, "notes.txt", b"hello\x00world")
    assert binary_txt.status_code == 415
    assert (await upload(api, cid, "notes.txt", "héllo wörld".encode())).status_code == 201
    assert (await upload(api, cid, "empty.pdf", b"")).status_code == 422
    assert (await upload(api, cid, "noext", PDF)).status_code == 415
    monkeypatch.setattr(get_config(), "max_upload_bytes", 500)
    big = await upload(api, cid, "big.pdf", PDF)
    assert (big.status_code, big.json()["error"]["code"]) == (413, "payload_too_large")
    leftovers = list((get_config().files_dir / ".incoming").iterdir())
    assert leftovers == []  # rejected uploads leave nothing behind
    assert (
        await api.post(f"{BASE}/widgets/{cid}/attachments", files={"file": ("a.pdf", PDF)})
    ).status_code == 404


async def test_activity_feed_cursor_filters_and_append_only(api: httpx.AsyncClient) -> None:
    ids = [(await api.post(f"{BASE}/clients", json={"name": f"Client {i}"})).json()["id"] for i in range(5)]
    page1 = (await api.get(f"{BASE}/activities", params={"limit": 2})).json()
    assert len(page1["items"]) == 2 and page1["next_cursor"]
    page2 = (await api.get(f"{BASE}/activities", params={"limit": 2, "cursor": page1["next_cursor"]})).json()
    page3 = (await api.get(f"{BASE}/activities", params={"limit": 2, "cursor": page2["next_cursor"]})).json()
    seen = [a["entity_id"] for p in (page1, page2, page3) for a in p["items"]]
    assert seen == ids[::-1] and page3["next_cursor"] is None  # newest first, no gaps or repeats

    assert len((await api.get(f"{BASE}/activities", params={"entity_id": ids[0]})).json()["items"]) == 1
    assert (await api.get(f"{BASE}/activities", params={"q": "client 3"})).json()["items"][0][
        "entity_id"
    ] == ids[3]
    assert (await api.get(f"{BASE}/activities", params={"entity_type__in": "lead"})).json()["items"] == []
    assert (await api.get(f"{BASE}/activities", params={"cursor": "garbage"})).status_code == 400
    assert (await api.get(f"{BASE}/activities", params={"limit": 500})).status_code == 422

    async with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            await conn.execute(text("UPDATE activities SET summary = 'tampered'"))
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            await conn.execute(text("DELETE FROM activities"))
    # The API exposes no way to change history.
    assert (await api.delete(f"{BASE}/activities")).status_code == 405


async def test_global_search(api: httpx.AsyncClient, platform_id: str) -> None:
    await api.post(f"{BASE}/clients", json={"name": "Acme Retail"})
    await api.post(f"{BASE}/leads", json={"title": "Acme portal", "platform_id": platform_id})
    await api.post(
        f"{BASE}/proposals",
        json={"platform_id": platform_id, "job_title": "Build for ACME", "cover_letter": "x"},
    )
    await api.post(f"{BASE}/clients", json={"name": "Unrelated"})
    hits = (await api.get(f"{BASE}/search", params={"q": "acme"})).json()
    assert sorted(h["type"] for h in hits) == ["client", "lead", "proposal"]
    only = (await api.get(f"{BASE}/search", params={"q": "acme", "types": "client"})).json()
    assert [h["type"] for h in only] == ["client"]
    assert (await api.get(f"{BASE}/search", params={"q": ""})).status_code == 422


async def test_error_envelope_and_security_headers(api: httpx.AsyncClient) -> None:
    r = await api.get(f"{BASE}/clients/not-a-uuid")
    err = r.json()["error"]
    assert r.status_code == 422 and err["code"] == "validation_error" and err["request_id"]
    assert r.headers["x-request-id"] == err["request_id"]
    for header, value in (
        ("x-frame-options", "DENY"),
        ("x-content-type-options", "nosniff"),
        ("referrer-policy", "no-referrer"),
    ):
        assert r.headers[header] == value
    assert r.headers["content-security-policy"] == "default-src 'self'"
    missing = await api.get(f"{BASE}/nowhere")
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    health = await api.get("/health")
    assert health.json() == {"status": "ok"}
    assert (await api.get("/ready")).json() == {"status": "ready"}
