"""Phase 4 Production Hardening & API Budget Guardian Smoke Tests:

1. `LiveSessionBudgetGuard`:
   - Cuts session after 90s of acoustic silence (even when silent PCM frames arrive).
   - Resets silence timer when real vocal PCM16 energy arrives.
   - Cuts session at `MAX_LIVE_MINUTES_PER_SESSION` ceiling.
2. Sliding-window rate limiting (`429 Too Many Requests` + `Retry-After`) on protected routes.
3. Dynamic `ALLOWED_ORIGINS` & production WebSocket `Origin` enforcement.
"""

import struct

from httpx import AsyncClient
import pytest

from app.api.v1.live import is_ws_origin_allowed
from app.core.config import (
    Settings,
    build_async_engine_connect_args,
    normalize_database_url,
)
from app.core.rate_limit import LiveSessionBudgetGuard, rate_limiter


@pytest.fixture(autouse=True)
def _clear_rate_limiter() -> None:
    rate_limiter.reset()


def test_live_session_budget_guard_cuts_90s_silence_and_15m_max_duration() -> None:
    guard = LiveSessionBudgetGuard(
        silence_timeout_seconds=90.0,
        max_session_minutes=15.0,
        now=1000.0,
    )
    assert guard.check_violation(now=1089.0) is None

    # Sending silent PCM16 zeros at t=1085 must NOT reset the 90s vocal silence timer
    silent_pcm = b"\x00\x00" * 480
    assert guard.record_pcm_chunk(silent_pcm, now=1085.0) is False
    assert guard.check_violation(now=1090.5) == "silence_timeout"

    # Active vocal PCM16 amplitude resets silence timer
    loud_pcm = struct.pack("<h", 9000) * 480
    assert guard.record_pcm_chunk(loud_pcm, now=1091.0) is True
    assert guard.check_violation(now=1150.0) is None

    # Continuous speech still hits hard ceiling at 15 minutes (900 seconds: t=1900)
    guard.record_pcm_chunk(loud_pcm, now=1895.0)
    assert guard.check_violation(now=1900.1) == "max_duration_exceeded"


async def test_rate_limiter_enforces_429_with_retry_after_header(
    api_client: AsyncClient,
) -> None:
    # Default RATE_LIMIT_AUTH_PER_MIN is 20 req / 60s
    last_status = 0
    retry_header = ""
    for _ in range(21):
        resp = await api_client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@left.corp", "password": "wrongpassword"},
        )
        last_status = resp.status_code
        retry_header = resp.headers.get("retry-after", "")

    assert last_status == 429
    assert int(retry_header) >= 1
    rate_limiter.reset()


def test_strict_allowed_origins_and_ws_origin_guard_in_production() -> None:
    prod_settings = Settings(
        ENVIRONMENT="production",
        ALLOWED_ORIGINS="https://left-fluent-web-abc123-uc.a.run.app, https://fluent.left.corp/",
        DATABASE_URL="postgresql+asyncpg://u:p@localhost:5432/left_fluent_db",
        JWT_SECRET="prod-secret-with-at-least-32-chars-entropy",
        GEMINI_API_KEY="prod-key-placeholder-check",
        GEMINI_LIVE_MODEL="env-live",
        GEMINI_FAST_MODEL="env-fast",
        GEMINI_PRO_MODEL="env-pro",
        GEMINI_TTS_MODEL="env-tts",
        GCS_TTS_BUCKET="left-fluent-tts-cache",
    )

    assert prod_settings.effective_allowed_origins == [
        "https://left-fluent-web-abc123-uc.a.run.app",
        "https://fluent.left.corp",
    ]
    assert is_ws_origin_allowed(
        "https://left-fluent-web-abc123-uc.a.run.app", prod_settings
    )
    assert is_ws_origin_allowed("https://fluent.left.corp", prod_settings)
    assert not is_ws_origin_allowed("https://evil.example.com", prod_settings)
    assert not is_ws_origin_allowed(None, prod_settings)


def test_neon_database_url_auto_normalization_and_same_host_ws() -> None:
    raw_neon_psql = (
        "psql 'postgresql://db_user:dummy_pass@ep-example-pooler.us-east-1.aws.neon.tech"
        "/neondb?sslmode=require&channel_binding=require'"
    )
    normalized = normalize_database_url(raw_neon_psql)
    assert normalized == (
        "postgresql+asyncpg://db_user:dummy_pass@ep-example-pooler.us-east-1.aws.neon.tech"
        "/neondb?ssl=require&prepared_statement_cache_size=0"
    )
    assert build_async_engine_connect_args(normalized) == {"statement_cache_size": 0}
    assert normalize_database_url("sqlite+aiosqlite:///./dev.db") == "sqlite+aiosqlite:///./dev.db"

    unified_prod = Settings(
        ENVIRONMENT="production",
        ALLOWED_ORIGINS="",
        DATABASE_URL=raw_neon_psql,
        JWT_SECRET="prod-secret-with-at-least-32-chars-entropy",
        GEMINI_API_KEY="prod-key-placeholder-check",
        GEMINI_LIVE_MODEL="env-live",
        GEMINI_FAST_MODEL="env-fast",
        GEMINI_PRO_MODEL="env-pro",
        GEMINI_TTS_MODEL="env-tts",
        GCS_TTS_BUCKET="left-fluent-tts-cache",
    )
    assert unified_prod.DATABASE_URL == normalized
    assert is_ws_origin_allowed(
        "https://left-fluent.onrender.com",
        unified_prod,
        request_host="left-fluent.onrender.com",
    )
    assert not is_ws_origin_allowed(
        "https://attacker.example.com",
        unified_prod,
        request_host="left-fluent.onrender.com",
    )


async def test_private_invite_code_blocks_unauthorized_registration(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core import config as config_mod

    monkeypatch.setenv("ACCESS_INVITE_CODE", "LEFT2026")
    config_mod.get_settings.cache_clear()
    try:
        policy_resp = await api_client.get("/api/v1/auth/access-policy")
        assert policy_resp.status_code == 200
        assert policy_resp.json()["invite_code_required"] is True

        blocked = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": "intruso@example.com",
                "password": "PasswordSegura123",
                "display_name": "Intruso",
                "invite_code": "WRONG",
            },
        )
        assert blocked.status_code == 403

        allowed = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": "autorizado@example.com",
                "password": "PasswordSegura123",
                "display_name": "Usuario Autorizado",
                "invite_code": "LEFT2026",
            },
        )
        assert allowed.status_code == 201

        bad_pin = await api_client.post(
            "/api/v1/auth/quick-access",
            json={"access_code": "0000"},
        )
        assert bad_pin.status_code == 401

        good_pin = await api_client.post(
            "/api/v1/auth/quick-access",
            json={"access_code": "LEFT2026"},
        )
        assert good_pin.status_code == 200
        assert "access_token" in good_pin.json()
    finally:
        monkeypatch.delenv("ACCESS_INVITE_CODE", raising=False)
        config_mod.get_settings.cache_clear()


