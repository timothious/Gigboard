import httpx
from sqlalchemy import text

from app.core.db import engine
from tests.conftest import BASE, EMAIL, PASSWORD


async def test_setup_flow_and_singleton(anon: httpx.AsyncClient) -> None:
    assert (await anon.get(f"{BASE}/setup/status")).json() == {"setup_required": True}
    body = {"email": EMAIL, "display_name": "Owner", "password": PASSWORD}
    assert (await anon.post(f"{BASE}/setup", json=body)).status_code == 201
    assert (await anon.get(f"{BASE}/setup/status")).json() == {"setup_required": False}
    second = await anon.post(f"{BASE}/setup", json={**body, "email": "other@example.com"})
    assert second.status_code == 403
    assert second.json()["error"]["code"] == "forbidden"


async def test_setup_rejects_short_password(anon: httpx.AsyncClient) -> None:
    r = await anon.post(f"{BASE}/setup", json={"email": EMAIL, "display_name": "O", "password": "1234567"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    ok = await anon.post(f"{BASE}/setup", json={"email": EMAIL, "display_name": "O", "password": "12345678"})
    assert ok.status_code == 201  # exactly 8 characters is accepted


async def test_password_is_hashed_with_argon2id(api: httpx.AsyncClient) -> None:
    async with engine.connect() as conn:
        stored = (await conn.execute(text("SELECT password_hash FROM users"))).scalar_one()
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=1$")


async def test_protected_routes_require_auth(anon: httpx.AsyncClient) -> None:
    for path in ("/auth/me", "/leads", "/settings", "/platforms", "/activities"):
        r = await anon.get(f"{BASE}{path}")
        assert r.status_code == 401, path
        assert r.json()["error"]["code"] == "unauthenticated"


async def test_login_me_and_generic_failure(api: httpx.AsyncClient, anon: httpx.AsyncClient) -> None:
    assert (await api.get(f"{BASE}/auth/me")).json()["user"]["email"] == EMAIL
    bad_pw = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": "wrong-password-123"})
    bad_user = await api.post(
        f"{BASE}/auth/login", json={"email": "nobody@example.com", "password": "x" * 14}
    )
    assert bad_pw.status_code == bad_user.status_code == 401
    assert bad_pw.json()["error"]["message"] == bad_user.json()["error"]["message"]


async def test_cookies_are_httponly_and_strict(anon: httpx.AsyncClient) -> None:
    r = await anon.post(f"{BASE}/setup", json={"email": EMAIL, "display_name": "O", "password": PASSWORD})
    cookies = {h.split("=")[0]: h.lower() for h in r.headers.get_list("set-cookie")}
    assert "httponly" in cookies["gb_access"] and "samesite=strict" in cookies["gb_access"]
    assert "httponly" in cookies["gb_refresh"] and "path=/api/v1/auth" in cookies["gb_refresh"]
    assert "httponly" not in cookies["gb_csrf"]


async def test_csrf_required_for_writes(api: httpx.AsyncClient) -> None:
    token = api.headers.pop("X-CSRF-Token")
    r = await api.post(f"{BASE}/tags", json={"name": "x"})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "csrf_failed")
    api.headers["X-CSRF-Token"] = "wrong"
    assert (await api.post(f"{BASE}/tags", json={"name": "x"})).status_code == 403
    api.headers["X-CSRF-Token"] = token
    assert (await api.post(f"{BASE}/tags", json={"name": "x"})).status_code == 201


async def test_lockout_after_five_failures(api: httpx.AsyncClient) -> None:
    for _ in range(5):
        r = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": "wrong-password-123"})
        assert r.status_code == 401
    # Locked even with the right password; per-IP throttle also kicks in at this point.
    locked = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert locked.status_code in (423, 429)


async def test_account_lock_is_reported_as_423(api: httpx.AsyncClient) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE users SET locked_until = now() + interval '10 minutes'"))
    r = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert (r.status_code, r.json()["error"]["code"]) == (423, "account_locked")


async def test_refresh_rotates_and_reuse_revokes_family(api: httpx.AsyncClient) -> None:
    old_refresh = api.cookies.get("gb_refresh", path="/api/v1/auth")
    assert old_refresh
    r = await api.post(f"{BASE}/auth/refresh")
    assert r.status_code == 200
    new_refresh = api.cookies.get("gb_refresh", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh
    assert (await api.get(f"{BASE}/auth/me")).status_code == 200

    # Replaying the already-rotated token is treated as theft: the whole family is revoked.
    api.cookies.set("gb_refresh", old_refresh, path="/api/v1/auth")
    assert (await api.post(f"{BASE}/auth/refresh")).status_code == 401
    api.cookies.set("gb_refresh", new_refresh, path="/api/v1/auth")
    assert (await api.post(f"{BASE}/auth/refresh")).status_code == 401
    assert (await api.get(f"{BASE}/auth/me")).status_code == 401
    async with engine.connect() as conn:
        events = (await conn.execute(text("SELECT event FROM audit_log"))).scalars().all()
    assert "token_reuse" in events


async def test_logout_revokes_session(api: httpx.AsyncClient) -> None:
    assert (await api.post(f"{BASE}/auth/logout")).status_code == 204
    assert (await api.get(f"{BASE}/auth/me")).status_code == 401


async def test_change_password_revokes_other_sessions(api: httpx.AsyncClient) -> None:
    transport = api._transport
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as other:
        r = await other.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
        assert r.status_code == 200
        assert len((await api.get(f"{BASE}/auth/sessions")).json()) == 2

        new_password = "a brand new long passphrase"
        wrong = await api.post(
            f"{BASE}/auth/change-password",
            json={"current_password": "not the password", "new_password": new_password},
        )
        assert wrong.status_code == 401
        ok = await api.post(
            f"{BASE}/auth/change-password", json={"current_password": PASSWORD, "new_password": new_password}
        )
        assert ok.status_code == 204
        assert (await other.get(f"{BASE}/auth/me")).status_code == 401
        assert (await api.get(f"{BASE}/auth/me")).status_code == 200
    login = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": new_password})
    assert login.status_code == 200


async def test_sessions_list_and_revoke(api: httpx.AsyncClient) -> None:
    sessions = (await api.get(f"{BASE}/auth/sessions")).json()
    assert len(sessions) == 1 and sessions[0]["current"] is True
    assert (await api.delete(f"{BASE}/auth/sessions/{sessions[0]['id']}")).status_code == 204
    assert (await api.get(f"{BASE}/auth/me")).status_code == 401
