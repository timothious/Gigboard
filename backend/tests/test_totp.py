"""Optional two-step sign-in (FR-146, AC-SET-09)."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core import clock
from app.modules.auth import totp
from tests.conftest import BASE, EMAIL, PASSWORD

# Slightly in the past: login tokens are checked against the real clock and must not be issued in the future.
NOW = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=3)


def test_rfc6238_reference_vector() -> None:
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # base32 of "12345678901234567890"
    assert totp.code_at(secret, 59 // 30) == "287082"  # RFC 6238 appendix B, last 6 digits
    assert totp.matching_step(secret, "287082", 59, None) == 1
    assert totp.matching_step(secret, "287082", 59, 1) is None  # a used step never works again


def code(secret: str, at: datetime) -> str:
    return totp.code_at(secret, int(at.timestamp() // 30))


async def login(client: httpx.AsyncClient, **extra: object) -> httpx.Response:
    return await client.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD, **extra})


async def test_enrol_login_backup_codes_and_disable(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)
    setup = (await api.post(f"{BASE}/auth/2fa/enroll")).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/Gigboard:") and setup["qr_svg"].startswith("<svg")
    secret = setup["secret"]
    assert (await api.post(f"{BASE}/auth/2fa/verify", json={"code": "000000"})).status_code == 422
    r = await api.post(f"{BASE}/auth/2fa/verify", json={"code": code(secret, NOW)})
    assert r.status_code == 200
    backup_codes = r.json()["backup_codes"]
    assert len(backup_codes) == 10
    assert (await api.get(f"{BASE}/auth/me")).json()["user"]["totp_enabled"] is True
    assert (await api.post(f"{BASE}/auth/2fa/enroll")).status_code == 409  # turn it off first

    later = NOW + timedelta(seconds=90)  # a later time step, still before the real time
    monkeypatch.setattr(clock, "now", lambda: later)
    missing = await login(api)
    assert missing.status_code == 401 and missing.json()["error"]["code"] == "totp_required"
    wrong = await login(api, totp_code="123456")
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "invalid_totp"
    current = code(secret, later)
    assert (await login(api, totp_code=current)).status_code == 200
    replay = await login(api, totp_code=current)
    assert replay.status_code == 401  # the same code cannot be used twice

    assert (await login(api, totp_code=backup_codes[0].upper())).status_code == 200  # backup codes work once
    assert (await login(api, totp_code=backup_codes[0])).status_code == 401
    bad_password = await login(api, password="wrong password!", totp_code=backup_codes[1])
    assert bad_password.json()["error"]["code"] == "unauthenticated"  # the code is not even looked at
    assert (await login(api, totp_code=backup_codes[1])).status_code == 200  # so it was not used up

    api.headers["X-CSRF-Token"] = api.cookies["gb_csrf"]
    refused = await api.post(f"{BASE}/auth/2fa/disable", json={"password": PASSWORD, "code": "999999"})
    assert refused.status_code == 401
    off = await api.post(f"{BASE}/auth/2fa/disable", json={"password": PASSWORD, "code": backup_codes[2]})
    assert off.status_code == 204
    assert (await login(api)).status_code == 200
    events = [e["event"] for e in (await api.get(f"{BASE}/audit-log")).json()["items"]]
    assert {"totp_enabled", "totp_disabled", "backup_code_used"} <= set(events)
