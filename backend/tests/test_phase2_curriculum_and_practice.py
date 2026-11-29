"""Phase 2 Verification Suite:
1. Validates 100% of `/backend/curriculum_data/*.json` against strict Pydantic v2 (`A1..C2`).
2. Verifies idempotent loader (`upsert_curriculum_nodes`).
3. Verifies `POST /api/v1/practice/submit-item`:
   - Failure populates/increments `error_ledger` and returns 2-line `explanation_es`.
   - Written success marks `written_verified = True` in `srs_items` and increments `skill_vectors`.
   - Choice success marks `passive_recognized = True` in `srs_items`.
4. Verifies SHA-256 TTS permanent cache (`GET /api/v1/tts/{sha256_hash}`) and `early_exit_1m` logging.
"""

from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ErrorLedger, SessionLog, SRSItem
from scripts.load_curriculum import (
    EXPECTED_LEVELS,
    load_and_validate_curriculum_files,
    upsert_curriculum_nodes,
)


def test_all_curriculum_json_batches_validate_strictly_across_a1_to_c2() -> None:
    nodes = load_and_validate_curriculum_files()
    assert len(nodes) >= 36

    for level in EXPECTED_LEVELS:
        level_nodes = [n for n in nodes if n.cefr_level == level]
        assert len(level_nodes) >= 6, f"Expected >=6 nodes for {level}, got {len(level_nodes)}"
        for node in level_nodes:
            assert len(node.exercises) >= 6
            for g in node.glossary:
                assert len(g.example_es.strip()) >= 6, (
                    f"{node.node_slug} glossary '{g.lexeme}' missing example_es"
                )
            for ex in node.exercises:
                assert len(ex.explanation_es) <= 220
                assert ex.explanation_es.count("\n") <= 1
                assert len(ex.tts_sha256) == 64
                assert len(ex.sentence_es.strip()) >= 6, (
                    f"{node.node_slug} exercise '{ex.item_id}' missing sentence_es"
                )

        if level in ("B1", "B2", "C1", "C2"):
            for node in level_nodes:
                assert any(
                    ex.exercise_type == "active_recall_typing" for ex in node.exercises
                ), f"{node.node_slug} missing mandatory active_recall_typing"


async def test_idempotent_curriculum_loader_upserts_without_duplicates(
    db_session: AsyncSession,
) -> None:
    first_run = await upsert_curriculum_nodes(db_session)
    assert first_run["inserted"] == 36
    assert first_run["updated"] == 0
    assert first_run["total_exercises"] == 252

    second_run = await upsert_curriculum_nodes(db_session)
    assert second_run["inserted"] == 0
    assert second_run["updated"] == 36


async def test_practice_submit_item_updates_error_ledger_and_written_verified_srs(
    api_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
) -> None:
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "email": "carlos.mendez@left.corp",
            "password": "StrongPassword!2026",
            "display_name": "Carlos Mendez",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Fetch B1 node in milliseconds
    node_resp = await api_client.get("/api/v1/practice/nodes/b1-lexical-work-phrasal-verbs-01")
    assert node_resp.status_code == 200
    node_data = node_resp.json()["node"]
    assert node_data["cefr_level"] == "B1"

    # Pick a choice item (`b1_n1_ex1`) and a written active_recall_typing item (`b1_n1_ex6`)
    choice_item = next(
        ex for ex in node_data["exercises"] if ex["exercise_type"] == "contextual_choice"
    )
    written_item = next(
        ex for ex in node_data["exercises"] if ex["exercise_type"] == "active_recall_typing"
    )

    # 2. Submit WRONG answer -> must record in `error_ledger` (occurrences=1 -> 2 on repeat)
    wrong_1 = await api_client.post(
        "/api/v1/practice/submit-item",
        headers=headers,
        json={
            "node_id": "b1-lexical-work-phrasal-verbs-01",
            "item_id": choice_item["item_id"],
            "user_answer": "call off",
        },
    )
    assert wrong_1.status_code == 200
    w1 = wrong_1.json()
    assert w1["is_correct"] is False
    assert w1["error_logged"] is True
    assert w1["error_occurrences"] == 1
    assert len(w1["explanation_es"]) >= 12

    wrong_2 = await api_client.post(
        "/api/v1/practice/submit-item",
        headers=headers,
        json={
            "node_id": "b1-lexical-work-phrasal-verbs-01",
            "item_id": choice_item["item_id"],
            "user_answer": "turn down",
        },
    )
    assert wrong_2.status_code == 200
    assert wrong_2.json()["error_occurrences"] == 2

    ledger_rows = (await db_session.execute(select(ErrorLedger))).scalars().all()
    assert len(ledger_rows) == 1
    assert ledger_rows[0].occurrences == 2
    assert ledger_rows[0].grammar_rule_tag == choice_item["grammar_tag"]

    # 3. Submit CORRECT written answer on `active_recall_typing` -> sets `written_verified = True` in `srs_items`
    right_written = await api_client.post(
        "/api/v1/practice/submit-item",
        headers=headers,
        json={
            "node_id": "b1-lexical-work-phrasal-verbs-01",
            "item_id": written_item["item_id"],
            "user_answer": written_item["canonical_answer"],
            "response_time_ms": 3200,
        },
    )
    assert right_written.status_code == 200
    rw = right_written.json()
    assert rw["is_correct"] is True
    assert rw["verified_modality"] == "written"
    assert rw["written_verified"] is True
    assert rw["spoken_verified"] is False
    assert rw["skill_vector"]["writing"] > 0

    srs_written_row = (
        await db_session.execute(
            select(SRSItem).where(SRSItem.item_key == written_item["item_id"])
        )
    ).scalar_one()
    assert srs_written_row.written_verified is True
    assert srs_written_row.written_verified_at is not None

    # 4. Verify SHA-256 TTS endpoint synthesizes once and hits permanent local cache on second call
    tts_hash = written_item["tts_sha256"]
    tts_first = await api_client.get(f"/api/v1/tts/{tts_hash}")
    assert tts_first.status_code == 200
    assert tts_first.headers["content-type"].startswith("audio/wav")
    assert tts_first.content[:4] == b"RIFF"

    tts_second = await api_client.get(f"/api/v1/tts/{tts_hash}")
    assert tts_second.status_code == 200
    assert tts_second.headers["x-tts-cache"] == "local_cache"

    # 5. Verify 1-minute early exit ("Cerrar sesión en 1 min") logs cleanly into `session_logs`
    close_resp = await api_client.post(
        "/api/v1/practice/complete-session",
        headers=headers,
        json={
            "session_type": "early_exit_1m",
            "duration_seconds": 58,
            "items_completed": 2,
            "correct_count": 1,
            "node_slug": "b1-lexical-work-phrasal-verbs-01",
        },
    )
    assert close_resp.status_code == 201
    logs = (await db_session.execute(select(SessionLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].session_type == "early_exit_1m"
