import httpx
from sqlalchemy import text

from app import cli
from app.core.db import engine
from tests.conftest import BASE, EMAIL, PASSWORD


async def test_reset_password_revokes_sessions_and_unlocks(api: httpx.AsyncClient) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET failed_login_count = 7, locked_until = now() + interval '1 hour'")
        )
    new_password = "recovered with the cli 123"
    await cli._reset_password(new_password)

    assert (await api.get(f"{BASE}/auth/me")).status_code == 401  # old session revoked
    old = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert old.status_code == 401
    ok = await api.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": new_password})
    assert ok.status_code == 200
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT count(*) FROM audit_log WHERE details->>'via' = 'cli'"))
        ).scalar_one() == 1
