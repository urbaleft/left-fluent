"""End-to-end API v1, Elastic Session Builder, and Architectural Governance tests."""

from pathlib import Path
import re

from httpx import AsyncClient

from app.ai.client import compute_tts_sha256_key


async def test_health_endpoint_verifies_db_and_critical_vars(api_client: AsyncClient) -> None:
    resp = await api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database_connected"] is True
    assert body["critical_env_ready"] is True
    assert all(body["checks"].values())


async def test_auth_register_initializes_skill_vectors_and_dashboard_flow(
    api_client: AsyncClient,
) -> None:
    reg_resp = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "Elena.Rojas@left.corp",
            "password": "StrongPassword!2026",
            "display_name": "Elena Rojas",
            "native_lang": "es",
            "daily_goal_minutes": 10,
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    token = reg_data["access_token"]
    assert reg_data["user"]["email"] == "elena.rojas@left.corp"
    assert reg_data["skill_vector"]["cefr_level"] == "A1"
    assert reg_data["skill_vector"]["speaking"] == 0

    # Duplicate email returns 409
    dup_resp = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "elena.rojas@left.corp",
            "password": "StrongPassword!2026",
            "display_name": "Elena Rojas",
        },
    )
    assert dup_resp.status_code == 409

    # Login succeeds
    login_resp = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "ELENA.ROJAS@left.corp", "password": "StrongPassword!2026"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["access_token"]

    # Dashboard returns 5 skill vectors + needs_placement_test = True
    dash_resp = await api_client.get(
        "/api/v1/me/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["needs_placement_test"] is True
    assert dash["active_streak_days"] == 0
    assert dash["pending_errors_count"] == 0
    assert set(dash["skill_vector"].keys()) >= {
        "listening",
        "speaking",
        "writing",
        "grammar",
        "lexical_range",
        "cefr_level",
    }

    # Plan standard 10-minute session: 2m (120s) -> 3m (180s) -> 3m (180s) -> 2m (120s) & 70/30 mix
    plan_10 = await api_client.post(
        "/api/v1/sessions/plan",
        json={"target_minutes": 10},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert plan_10.status_code == 200
    p10 = plan_10.json()
    assert p10["session_mode"] == "standard_10m"
    assert p10["total_allocated_seconds"] == 600
    assert [b["allocated_seconds"] for b in p10["blocks"]] == [120, 180, 180, 120]
    assert p10["cognitive_mix"]["consolidated_ratio"] == 0.70
    assert p10["cognitive_mix"]["friction_i_plus_1_ratio"] == 0.30
    assert p10["generated_in_zero_ms_mode"] is True

    # Plan 5-minute express session & 20-minute immersion & 1-minute early exit
    plan_5 = await api_client.post(
        "/api/v1/sessions/plan",
        json={"target_minutes": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert plan_5.status_code == 200
    assert plan_5.json()["session_mode"] == "express_5m"
    assert plan_5.json()["total_allocated_seconds"] == 300

    plan_20 = await api_client.post(
        "/api/v1/sessions/plan",
        json={"target_minutes": 20},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert plan_20.status_code == 200
    assert plan_20.json()["session_mode"] == "immersion_20m_plus"
    assert plan_20.json()["total_allocated_seconds"] == 1200

    plan_1 = await api_client.post(
        "/api/v1/sessions/plan",
        json={"target_minutes": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert plan_1.status_code == 200
    assert plan_1.json()["session_mode"] == "early_exit_1m"
    assert plan_1.json()["total_allocated_seconds"] == 60


def test_architectural_governance_zero_hardcoded_models_and_exclusive_sdk() -> None:
    app_root = Path(__file__).resolve().parents[1] / "app"
    hardcoded_model_pattern = re.compile(r"gemini-[0-9]\.[0-9]", re.IGNORECASE)

    for py_file in app_root.rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        assert "google.generativeai" not in source, f"Deprecated SDK in {py_file}"
        assert "google-generativeai" not in source, f"Deprecated SDK ref in {py_file}"
        assert not hardcoded_model_pattern.search(source), f"Hardcoded Gemini model in {py_file}"

    # Deterministic SHA-256 TTS key check
    h1 = compute_tts_sha256_key("  Could I get   an oat latte? ", voice_profile="en-US")
    h2 = compute_tts_sha256_key("Could I get an oat latte?", voice_profile="en-US")
    assert h1 == h2 and len(h1) == 64
