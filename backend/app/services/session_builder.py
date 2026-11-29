"""Elastic Session Builder (`SPEC.md` §5.2) — 0 ms Database-Driven Queue Assembly.

Constructs personalized sessions across the 4 elastic envelopes:
- `early_exit_1m`      (60s): 1-minute atomic consolidation sprint (zero penalty)
- `express_5m`         (300s): 1m error rescue -> 1.5m input -> 1.5m voice -> 1m writing
- `standard_10m`       (600s): 2m error rescue -> 3m input -> 3m voice -> 2m writing
- `immersion_20m_plus` (1200s+): 20% rescue -> 25% input -> 35% voice -> 20% writing

Strictly enforces the 70% Consolidated Mastery / 30% Controlled Friction (i+1) cognitive mix.
"""

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CurriculumNode, ErrorLedger, SkillVector, SRSItem
from app.schemas.api import (
    CEFRLevel,
    CognitiveMixOut,
    PlannedItemOut,
    SessionBlockOut,
    SessionMode,
    SessionPlanResponse,
)
from app.services.curriculum_catalog import (
    adapt_node_payload_for_session_builder,
    ensure_starter_curriculum_seeded,
)

SKILL_AXES: tuple[str, ...] = (
    "listening",
    "speaking",
    "writing",
    "grammar",
    "lexical_range",
)


def resolve_session_mode(target_minutes: int) -> tuple[SessionMode, int]:
    """Map requested minutes to canonical elastic session mode and total seconds."""
    if target_minutes <= 2:
        return "early_exit_1m", 60
    if target_minutes <= 7:
        return "express_5m", 300
    if target_minutes <= 15:
        return "standard_10m", 600
    clamped_minutes = max(20, min(target_minutes, 90))
    return "immersion_20m_plus", clamped_minutes * 60


def compute_time_allocation(session_mode: SessionMode, total_seconds: int) -> dict[str, int]:
    """Return exact per-block durations matching SPEC.md §5.2."""
    if session_mode == "early_exit_1m":
        return {"consolidation_sprint": 60}
    if session_mode == "standard_10m":
        # Exact canonical 10-minute split: 2m -> 3m -> 3m -> 2m
        return {
            "error_rescue": 120,
            "curriculum_input": 180,
            "live_conversation": 180,
            "focused_writing": 120,
        }
    if session_mode == "express_5m":
        return {
            "error_rescue": 60,
            "curriculum_input": 90,
            "live_conversation": 90,
            "focused_writing": 60,
        }

    # immersion_20m_plus: 20% / 25% / 35% / 20%
    rescue = int(round(total_seconds * 0.20))
    curr_input = int(round(total_seconds * 0.25))
    voice = int(round(total_seconds * 0.35))
    writing = max(120, total_seconds - (rescue + curr_input + voice))
    return {
        "error_rescue": rescue,
        "curriculum_input": curr_input,
        "live_conversation": voice,
        "focused_writing": writing,
    }


def compute_70_30_slot_counts(total_slots: int) -> tuple[int, int]:
    """Compute exact integer counts preserving 70% consolidated / 30% friction (i+1)."""
    if total_slots <= 1:
        return (1, 0)
    friction_count = max(1, int(round(total_slots * 0.30)))
    consolidated_count = max(1, total_slots - friction_count)
    return consolidated_count, friction_count


def detect_weakest_skill(skill_vector: SkillVector) -> str:
    """Identify the lowest-scoring skill axis (prioritizing productive bottlenecks on ties)."""
    scores: dict[str, int] = {
        "speaking": skill_vector.speaking,
        "writing": skill_vector.writing,
        "listening": skill_vector.listening,
        "grammar": skill_vector.grammar,
        "lexical_range": skill_vector.lexical_range,
    }
    return min(scores, key=lambda axis: scores[axis])


def _select_best_node(
    nodes: list[CurriculumNode],
    cefr_level: CEFRLevel,
    weakest_skill: str,
) -> CurriculumNode:
    """Pick the highest-relevance 0-ms curriculum node for the learner's current level."""
    for node in nodes:
        if node.cefr_level == cefr_level and node.skill_focus == weakest_skill:
            return node
    for node in nodes:
        if node.cefr_level == cefr_level:
            return node
    return nodes[0]


async def build_elastic_session_plan(
    db: AsyncSession,
    *,
    user_id: Any,
    skill_vector: SkillVector,
    target_minutes: int,
) -> SessionPlanResponse:
    """Assemble a 0-ms structured Elastic Session Plan directly from PostgreSQL."""
    session_mode, total_seconds = resolve_session_mode(target_minutes)
    allocations = compute_time_allocation(session_mode, total_seconds)
    cefr_target = cast(CEFRLevel, skill_vector.cefr_level)
    weakest_skill = detect_weakest_skill(skill_vector)

    nodes = await ensure_starter_curriculum_seeded(db)
    selected_node = _select_best_node(nodes, cefr_target, weakest_skill)
    payload: dict[str, Any] = adapt_node_payload_for_session_builder(selected_node.node_payload)

    # Fetch unresolved errors ordered by highest recurrence
    errors_stmt = (
        select(ErrorLedger)
        .where(ErrorLedger.user_id == user_id, ErrorLedger.resolved.is_(False))
        .order_by(ErrorLedger.occurrences.desc(), ErrorLedger.last_seen_at.desc())
        .limit(5)
    )
    unresolved_errors = list((await db.execute(errors_stmt)).scalars().all())

    # Fetch user's SRS items (due items + items awaiting written/spoken verification)
    now = datetime.now(UTC)
    srs_stmt = (
        select(SRSItem)
        .where(SRSItem.user_id == user_id)
        .order_by(SRSItem.next_review.asc())
        .limit(12)
    )
    user_srs_items = list((await db.execute(srs_stmt)).scalars().all())

    # Build candidate pools for Consolidated (70%) and Friction i+1 (30%)
    consolidated_pool: list[PlannedItemOut] = []
    friction_pool: list[PlannedItemOut] = []

    for srs in user_srs_items:
        target_mod: str = "spoken" if not srs.spoken_verified else (
            "written" if not srs.written_verified else "passive"
        )
        prompt_text = str(srs.item_data.get("prompt_en", srs.item_key))
        expl_es = str(
            srs.item_data.get(
                "explanation_es",
                "Refuerzo espaciado FSRS para consolidar fluidez automática.",
            )
        )
        is_due_or_lapsed = srs.state in ("new", "relearning") or (
            srs.next_review.replace(tzinfo=UTC) <= now
            if srs.next_review.tzinfo is None
            else srs.next_review <= now
        )
        item_out = PlannedItemOut(
            item_key=srs.item_key,
            zone="friction_i_plus_1" if srs.lapses > 0 and is_due_or_lapsed else "consolidated",
            target_modality=cast(Any, target_mod),
            prompt_en=prompt_text,
            explanation_es=expl_es,
            cefr_level=cefr_target,
        )
        if item_out.zone == "consolidated":
            consolidated_pool.append(item_out)
        else:
            friction_pool.append(item_out)

    for err in unresolved_errors:
        friction_pool.append(
            PlannedItemOut(
                item_key=f"err_{err.grammar_rule_tag}",
                zone="friction_i_plus_1",
                target_modality="spoken" if err.modality == "speaking" else "written",
                prompt_en=err.corrected_form,
                explanation_es=err.explanation_es,
                cefr_level=cefr_target,
            )
        )

    # Supplement pools from the pre-generated curriculum node (0 ms, 0 LLM tokens)
    for raw_c in payload.get("consolidated_items", []):
        consolidated_pool.append(
            PlannedItemOut(
                item_key=str(raw_c["item_key"]),
                zone="consolidated",
                target_modality="passive",
                prompt_en=str(raw_c["prompt_en"]),
                explanation_es=str(raw_c["explanation_es"]),
                cefr_level=cast(CEFRLevel, selected_node.cefr_level),
            )
        )

    for raw_f in payload.get("friction_items", []):
        friction_pool.append(
            PlannedItemOut(
                item_key=str(raw_f["item_key"]),
                zone="friction_i_plus_1",
                target_modality="spoken",
                prompt_en=str(raw_f["prompt_en"]),
                explanation_es=str(raw_f["explanation_es"]),
                cefr_level=cast(CEFRLevel, selected_node.cefr_level),
            )
        )

    # Ensure non-empty pools for exact 70/30 slicing
    while len(consolidated_pool) < 14:
        base_item = consolidated_pool[len(consolidated_pool) % len(consolidated_pool)]
        consolidated_pool.append(base_item)
    while len(friction_pool) < 6:
        base_f = friction_pool[len(friction_pool) % len(friction_pool)]
        friction_pool.append(base_f)

    # Early Exit 1-Minute Mode (`early_exit_1m`)
    if session_mode == "early_exit_1m":
        sprint_item = consolidated_pool[0]
        return SessionPlanResponse(
            session_mode=session_mode,
            requested_minutes=target_minutes,
            total_allocated_seconds=60,
            cefr_target=cefr_target,
            weakest_skill_focus=weakest_skill,
            early_exit_1m_available=True,
            generated_in_zero_ms_mode=True,
            cognitive_mix=CognitiveMixOut(
                consolidated_ratio=1.0,
                friction_i_plus_1_ratio=0.0,
                consolidated_items_count=1,
                friction_items_count=0,
            ),
            blocks=[
                SessionBlockOut(
                    block_order=1,
                    block_type="consolidation_sprint",
                    title_es="Cierre Limpio en 1 Minuto (Consolidación sin Penalización)",
                    allocated_seconds=60,
                    target_skill=weakest_skill,
                    node_slug=selected_node.node_slug,
                    items=[sprint_item],
                )
            ],
        )

    # Standard 70% Consolidated / 30% Controlled Friction (i+1) across 10 canonical slots
    total_slots = 10 if session_mode != "immersion_20m_plus" else 20
    target_consolidated, target_friction = compute_70_30_slot_counts(total_slots)

    chosen_consolidated = consolidated_pool[:target_consolidated]
    chosen_friction = friction_pool[:target_friction]

    # Distribute the 70/30 items cleanly across the 4 pedagogical blocks:
    # Block 1: Error Rescue & SRS Due
    b1_items = chosen_friction[: max(1, target_friction // 3)] + chosen_consolidated[:2]
    # Block 2: New Curriculum Input (0 ms)
    b2_items = (
        chosen_consolidated[2 : 2 + max(2, target_consolidated // 3)]
        + chosen_friction[max(1, target_friction // 3) : max(2, (2 * target_friction) // 3)]
    )
    # Block 3: Live Conversation (3 Missions / Shadow Fluency)
    used_c = 2 + max(2, target_consolidated // 3)
    used_f = max(2, (2 * target_friction) // 3)
    b3_items = [
        item.model_copy(update={"target_modality": "spoken"})
        for item in (chosen_consolidated[used_c : used_c + 2] + chosen_friction[used_f:])
    ]
    # Block 4: Focused 3-Layer Writing
    b4_items = [
        item.model_copy(update={"target_modality": "written"})
        for item in chosen_consolidated[used_c + 2 :]
    ]

    actual_consolidated = len(chosen_consolidated)
    actual_friction = len(chosen_friction)
    actual_total = actual_consolidated + actual_friction

    blocks = [
        SessionBlockOut(
            block_order=1,
            block_type="error_rescue",
            title_es="Rescate Quirúrgico de Errores y Memoria FSRS",
            allocated_seconds=allocations["error_rescue"],
            target_skill="grammar",
            items=b1_items,
        ),
        SessionBlockOut(
            block_order=2,
            block_type="curriculum_input",
            title_es=f"Input Estructurado 0 ms: {selected_node.title}",
            allocated_seconds=allocations["curriculum_input"],
            target_skill=selected_node.skill_focus,
            node_slug=selected_node.node_slug,
            items=b2_items,
        ),
        SessionBlockOut(
            block_order=3,
            block_type="live_conversation",
            title_es="Conversación Viva con 3 Misiones Autoverificables",
            allocated_seconds=allocations["live_conversation"],
            target_skill="speaking",
            node_slug=selected_node.node_slug,
            conversational_mode="roleplay_3_missions",
            missions_es=list(payload.get("missions_es", [])),
            items=b3_items,
        ),
        SessionBlockOut(
            block_order=4,
            block_type="focused_writing",
            title_es="Reto Escrito Focalizado (Evaluación en 3 Capas)",
            allocated_seconds=allocations["focused_writing"],
            target_skill="writing",
            node_slug=selected_node.node_slug,
            writing_prompt_en=str(payload.get("writing_prompt_en", "")),
            items=b4_items,
        ),
    ]

    return SessionPlanResponse(
        session_mode=session_mode,
        requested_minutes=target_minutes,
        total_allocated_seconds=sum(b.allocated_seconds for b in blocks),
        cefr_target=cefr_target,
        weakest_skill_focus=weakest_skill,
        early_exit_1m_available=True,
        generated_in_zero_ms_mode=True,
        cognitive_mix=CognitiveMixOut(
            consolidated_ratio=round(actual_consolidated / actual_total, 2),
            friction_i_plus_1_ratio=round(actual_friction / actual_total, 2),
            consolidated_items_count=actual_consolidated,
            friction_items_count=actual_friction,
        ),
        blocks=blocks,
    )
