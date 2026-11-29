"""Phase 3 Automated Verification Suite (Mocks of official `google-genai` SDK):

1. CAT Adaptive Evaluator (`+80` / `-80` jump from `450`, confidence narrowing, 5-axis
   `skill_vectors` initialization, asymmetry detection, and `needs_placement_test -> False`).
2. Live Tutor Dynamic Prompt Injection + Silent Async Tool Calling (`log_silent_grammar_error`,
   `mark_mission_objective_completed`, `verify_spoken_lexeme`).
3. Advanced 3-Layer Writing Coach (`GEMINI_PRO_MODEL` mock with strict Pydantic `response_schema`,
   `writing_submissions`, `error_ledger`, and up to 3 `srs_items` insertions).
4. Gemini Ultra Bridge full cycle (`export-prompt` -> `import-report` JSON + `GEMINI_FAST_MODEL`
   fallback mock).
"""

from datetime import UTC, datetime
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.cat_evaluator import (
    INITIAL_CAT_DIFFICULTY,
    CATTraceEntry,
    OralDiagnosticEvaluationSchema,
    compute_cat_vectors_and_asymmetries,
    compute_next_cat_difficulty,
)
from app.ai.client import GeminiGateway
from app.ai.live_tutor import (
    LiveToolExecutor,
    build_live_system_instruction,
    gather_live_learner_context,
)
from app.ai.session_auditor import parse_ultra_report_input
from app.ai.writing_coach import evaluate_and_persist_writing
from app.core.config import Settings
from app.models.entities import (
    ErrorLedger,
    SessionLog,
    SkillVector,
    SRSItem,
    User,
    WritingSubmission,
)


def _make_mocked_gateway(response_json_str: str) -> tuple[GeminiGateway, AsyncMock]:
    """Build a GeminiGateway with a non-placeholder key and mocked `client.aio.models.generate_content`."""
    cfg = Settings(
        ENVIRONMENT="production",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        JWT_SECRET="prod-test-secret-with-more-than-32-characters",
        GEMINI_API_KEY="live_sdk_mock_key_1234567890",
        GEMINI_LIVE_MODEL="env-configured-live-model",
        GEMINI_FAST_MODEL="env-configured-fast-model",
        GEMINI_PRO_MODEL="env-configured-pro-model",
        GEMINI_TTS_MODEL="env-configured-tts-model",
        GCS_TTS_BUCKET="left-fluent-tts-cache",
    )
    gw = GeminiGateway(cfg)
    mock_generate = AsyncMock(return_value=SimpleNamespace(text=response_json_str))
    fake_client = MagicMock()
    fake_client.aio.models.generate_content = mock_generate
    gw._client = fake_client
    return gw, mock_generate


async def test_cat_adaptive_jumps_and_full_placement_flow(
    api_client: AsyncClient,
) -> None:
    # 1. Pure mathematical jump check: starts at 450 -> fast hit +80 = 530 -> miss -80 = 450
    d1, r1 = compute_next_cat_difficulty(
        INITIAL_CAT_DIFFICULTY, is_correct=True, response_time_ms=3500, step_index=0
    )
    assert d1 == 530

    d2, r2 = compute_next_cat_difficulty(
        d1, is_correct=False, response_time_ms=5000, step_index=1
    )
    assert d2 == 450
    assert r2 < r1  # Confidence interval narrows

    # Asymmetry detection when reading/grammar is B2 (~620) and speaking is A2 (~260)
    trace = [
        CATTraceEntry(
            item_id="b2_n2_ex1",
            skill_axis="grammar",
            item_difficulty=530,
            is_correct=True,
            resulting_difficulty=610,
        ),
        CATTraceEntry(
            item_id="b2_n5_ex1",
            skill_axis="lexical_range",
            item_difficulty=610,
            is_correct=True,
            resulting_difficulty=670,
        ),
    ]
    oral = OralDiagnosticEvaluationSchema(
        listening_comprehension_score=590,
        spoken_fluency_score=260,
        grammar_control_score=600,
        lexical_range_score=580,
        encouraging_summary_es="Gran base estructural; enfocaremos fluidez hablada.",
    )
    vectors, cefr, asymmetries = compute_cat_vectors_and_asymmetries(trace, oral)
    assert vectors["grammar"] > vectors["speaking"]
    assert len(asymmetries) == 1
    assert asymmetries[0].weakest_axis == "speaking"
    assert cefr in ("B1", "B2")

    # 2. End-to-end API flow: /cat/start -> /cat/step -> /cat/finalize flips needs_placement_test to False
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "sofia.cat@left.corp",
            "password": "StrongPassword!2026",
            "display_name": "Sofia CAT",
        },
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    start = await api_client.post("/api/v1/cat/start", headers=headers)
    assert start.status_code == 200
    assert start.json()["current_difficulty"] == 450
    first_item = start.json()["next_item"]

    step_resp = await api_client.post(
        "/api/v1/cat/step",
        headers=headers,
        json={
            "item_id": first_item["item_id"],
            "user_answer": "wrong_answer_probe",
            "response_time_ms": 3000,
            "current_difficulty": 450,
            "trace": [],
        },
    )
    assert step_resp.status_code == 200
    assert step_resp.json()["current_difficulty"] == 370  # 450 - 80

    fin_resp = await api_client.post(
        "/api/v1/cat/finalize",
        headers=headers,
        json={
            "trace": step_resp.json()["trace"],
            "oral_transcript": "I have worked in software operations for three years, although speaking live is still challenging.",
            "duration_seconds": 235,
        },
    )
    assert fin_resp.status_code == 200
    assert fin_resp.json()["skill_vector"]["speaking"] > 0

    dash = await api_client.get("/api/v1/me/dashboard", headers=headers)
    assert dash.json()["needs_placement_test"] is False


async def test_live_tutor_three_async_tools_and_context_injection(
    db_session: AsyncSession,
) -> None:
    user = User(
        email="live.user@left.corp",
        password_hash="hashed",
        display_name="Live Learner",
    )
    db_session.add(user)
    await db_session.flush()

    vec = SkillVector(
        user_id=user.id,
        listening=520,
        speaking=480,
        writing=510,
        grammar=500,
        lexical_range=495,
        cefr_level="B2",
        weekly_history=[],
    )
    srs = SRSItem(
        user_id=user.id,
        item_key="b2_having_said_that",
        item_data={
            "target_lexeme": "having said that",
            "prompt_en": "Having said that, latency is still high.",
        },
        state="review",
        stability=6.0,
        difficulty=4.5,
        passive_recognized=True,
        written_verified=True,
        spoken_verified=False,
    )
    db_session.add_all([vec, srs])
    await db_session.commit()

    executor = LiveToolExecutor(db_session, user_id=user.id)

    # Tool 1: log_silent_grammar_error
    res1, ev1 = await executor.execute_tool_call(
        "log_silent_grammar_error",
        {
            "raw_spoken": "It depends of the client budget",
            "native_correction": "It depends on the client's budget",
            "grammar_tag": "depend_on_preposition",
            "brief_tip_es": "Usa siempre 'depend on', jamás el calco 'depend of'.",
        },
    )
    assert res1["status"] == "logged"
    assert ev1["type"] == "silent_feedback_card"

    # Tool 2: mark_mission_objective_completed
    res2, ev2 = await executor.execute_tool_call(
        "mark_mission_objective_completed",
        {"objective_index": 1},
    )
    assert res2["objective_index"] == 1
    assert ev2["type"] == "mission_completed"
    assert 1 in ev2["completed_indices"]

    # Tool 3: verify_spoken_lexeme -> sets spoken_verified = True on SRSItem
    res3, ev3 = await executor.execute_tool_call(
        "verify_spoken_lexeme",
        {"lexeme": "having said that"},
    )
    assert res3["status"] == "verified"
    assert ev3["spoken_verified"] is True

    await db_session.refresh(srs)
    assert srs.spoken_verified is True

    # Context injection check
    ctx = await gather_live_learner_context(db_session, user_id=user.id, cefr_level="B2")
    prompt = build_live_system_instruction(
        mode="shadow_fluency",
        cefr_level="B2",
        pending_lexemes=ctx["pending_lexemes"],
        top_errors=ctx["top_errors"],
    )
    assert "depend_on_preposition" in prompt
    assert "Shadow Fluency" in prompt


async def test_writing_coach_three_layers_with_mocked_google_genai(
    db_session: AsyncSession,
) -> None:
    user = User(
        email="writer@left.corp",
        password_hash="hashed",
        display_name="Executive Writer",
    )
    db_session.add(user)
    await db_session.flush()
    vec = SkillVector(
        user_id=user.id,
        listening=680,
        speaking=640,
        writing=650,
        grammar=660,
        lexical_range=655,
        cefr_level="C1",
        weekly_history=[],
    )
    db_session.add(vec)
    await db_session.commit()

    mock_payload = json.dumps(
        {
            "direct_fix": "Although the project is complex, we depend on Q3 approval.",
            "native_rewrite": "Even though the rollout is complex, our timeline hinges on Q3 sign-off.",
            "c1_upgrade": "Complexities notwithstanding, Q4 delivery remains predicated on timely Q3 sign-off.",
            "rubric": {
                "cohesion": 88,
                "lexical_richness": 85,
                "grammatical_accuracy": 82,
                "naturalness": 86,
            },
            "coach_summary_es": "Excelente estructura argumentativa.\nCorregimos 'depend on' y elevamos a 'predicated on' en C1.",
            "detected_errors": [
                {
                    "raw_fragment": "depend of Q3 approval",
                    "corrected_fragment": "depend on Q3 approval",
                    "grammar_tag": "depend_on_preposition",
                    "explanation_es": "Siempre se construye 'depend on', nunca 'depend of'.",
                }
            ],
            "high_value_expressions": [
                {
                    "lexeme": "predicated on",
                    "context_example_en": "Delivery remains predicated on timely sign-off.",
                    "meaning_es": "sustentado en la premisa de",
                },
                {
                    "lexeme": "hinge on",
                    "context_example_en": "Our timeline hinges on Q3 approval.",
                    "meaning_es": "depender crucialmente de",
                },
            ],
        }
    )

    gw, mock_gen = _make_mocked_gateway(mock_payload)
    submission, evaluation, inserted_keys = await evaluate_and_persist_writing(
        db_session,
        user_id=user.id,
        skill_vector=vec,
        prompt_text="Write an executive status note on Q4 dependencies.",
        original_text="Although the project is complex, we depend of Q3 approval.",
        gateway=gw,
    )

    # Verify GEMINI_PRO_MODEL from settings was passed to google-genai
    assert mock_gen.await_count == 1
    called_kwargs = mock_gen.await_args.kwargs
    assert called_kwargs["model"] == "env-configured-pro-model"

    assert submission.cohesion == 88
    assert "predicated on" in evaluation.c1_upgrade
    assert len(inserted_keys) == 2

    saved_sub = (await db_session.execute(select(WritingSubmission))).scalar_one()
    assert saved_sub.id == submission.id

    saved_err = (await db_session.execute(select(ErrorLedger))).scalar_one()
    assert saved_err.grammar_rule_tag == "depend_on_preposition"


async def test_ultra_bridge_export_and_import_full_cycle(
    api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ultra@left.corp",
            "password": "StrongPassword!2026",
            "display_name": "Ultra Executive",
        },
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    exp_resp = await api_client.get("/api/v1/ultra-bridge/export-prompt", headers=headers)
    assert exp_resp.status_code == 200
    mega_prompt = exp_resp.json()["mega_prompt"]
    assert "LEFT_FLUENT_ULTRA_REPORT_V1" in mega_prompt

    pasted_report = """```json
    {
      "protocol": "LEFT_FLUENT_ULTRA_REPORT_V1",
      "practice_minutes": 40,
      "verified_spoken_lexemes": ["having said that", "trade-off"],
      "verified_written_lexemes": ["albeit"],
      "resolved_grammar_tags": [],
      "new_errors": [
        {
          "raw_input": "assist to the summit",
          "corrected_form": "attend the summit",
          "grammar_tag": "false_friend_attend_assist",
          "explanation_es": "Usa 'attend' sin preposición para asistir a un evento."
        }
      ],
      "fluency_rating_0_to_100": 90,
      "summary_es": "Gran fluidez de 40 minutos en negociación ejecutiva."
    }
    ```"""

    imp_resp = await api_client.post(
        "/api/v1/ultra-bridge/import-report",
        headers=headers,
        json={"raw_report": pasted_report},
    )
    assert imp_resp.status_code == 200
    imp = imp_resp.json()
    assert imp["verified_items_count"] == 2
    assert imp["after_vector"]["speaking"] > imp["before_vector"]["speaking"]

    # Also verify GEMINI_FAST_MODEL fallback when free-form text (non-JSON) is pasted
    fallback_json = json.dumps(
        {
            "protocol": "LEFT_FLUENT_ULTRA_REPORT_V1",
            "practice_minutes": 25,
            "verified_spoken_lexemes": ["spearhead"],
            "verified_written_lexemes": [],
            "resolved_grammar_tags": [],
            "new_errors": [],
            "fluency_rating_0_to_100": 82,
            "summary_es": "Resumen extraído automáticamente con modelo rápido.",
        }
    )
    gw, mock_fast = _make_mocked_gateway(fallback_json)
    parsed = await parse_ultra_report_input(
        "Practiqué 25 minutos en Gemini Ultra usando spearhead con fluidez 82/100.",
        gateway=gw,
    )
    assert mock_fast.await_args.kwargs["model"] == "env-configured-fast-model"
    assert parsed.practice_minutes == 25

    logs = (
        await db_session.execute(
            select(SessionLog).where(SessionLog.session_type == "gemini_ultra_import")
        )
    ).scalars().all()
    assert len(logs) == 1
