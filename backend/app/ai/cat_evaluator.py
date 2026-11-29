"""Agent 1 (Level 2): Computerized Adaptive Testing (CAT) Diagnostic Evaluator (`app/ai/cat_evaluator.py`).

Implements:
1. Interactive Adaptive Phase (8-10 items, ~2.5 min):
   - Starts at difficulty `450` (A2+/B1-).
   - Fast hit (< 12s) jumps `+80` pts (normal hit `+65` pts); miss drops `-80` pts.
   - Progressively narrows confidence interval across reading/lexical, grammar, and listening.
2. Diagnostic Oral Phase (90s):
   - Friendly interview system prompt allowing brief empathetic Spanish scaffolding if blocked.
   - Structured evaluation via `client.aio.models.generate_content` (`settings.GEMINI_FAST_MODEL`).
3. 5-Axis `skill_vectors` initialization (`0..1000`), `cefr_level` assignment, asymmetry detection,
   and automatic marking of surpassed prior curriculum nodes in `srs_items`.
"""

from datetime import UTC, datetime
from typing import Literal

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiGateway, get_gemini_gateway
from app.models.entities import CurriculumNode, SessionLog, SkillVector, SRSItem
from app.schemas.api import CEFRLevel
from app.services.curriculum_catalog import ensure_starter_curriculum_seeded

LEVEL_ANCHOR_SCORES: dict[str, int] = {
    "A1": 120,
    "A2": 280,
    "B1": 450,
    "B2": 610,
    "C1": 770,
    "C2": 910,
}

INITIAL_CAT_DIFFICULTY: int = 450
CAT_STEP_DELTA: int = 80
MIN_CAT_SCORE: int = 80
MAX_CAT_SCORE: int = 960


class CATItemOut(BaseModel):
    """Single adaptive calibration item served in 0 ms."""

    model_config = ConfigDict(extra="forbid")

    item_id: str
    node_slug: str
    cefr_level: CEFRLevel
    skill_axis: Literal["listening", "grammar", "lexical_range", "writing", "speaking"]
    difficulty_score: int = Field(..., ge=0, le=1000)
    exercise_type: str
    prompt_es: str
    prompt_en: str
    options: list[str] | None = None
    masked_sentence_en: str | None = None
    tts_sha256: str
    tts_text: str


class CATTraceEntry(BaseModel):
    """Recorded response step inside an active CAT placement run."""

    model_config = ConfigDict(extra="forbid")

    item_id: str
    skill_axis: Literal["listening", "grammar", "lexical_range", "writing", "speaking"]
    item_difficulty: int = Field(..., ge=0, le=1000)
    is_correct: bool
    response_time_ms: int = Field(default=4000, ge=0)
    resulting_difficulty: int = Field(..., ge=0, le=1000)


class OralDiagnosticEvaluationSchema(BaseModel):
    """Structured output schema for the 90-second diagnostic oral interview."""

    model_config = ConfigDict(extra="forbid")

    listening_comprehension_score: int = Field(..., ge=0, le=1000)
    spoken_fluency_score: int = Field(..., ge=0, le=1000)
    grammar_control_score: int = Field(..., ge=0, le=1000)
    lexical_range_score: int = Field(..., ge=0, le=1000)
    encouraging_summary_es: str = Field(..., min_length=12, max_length=240)


class SkillAsymmetryOut(BaseModel):
    """Detected gap between receptive/structural skills and active production."""

    model_config = ConfigDict(extra="forbid")

    strongest_axis: str
    strongest_score: int
    strongest_cefr: CEFRLevel
    weakest_axis: str
    weakest_score: int
    weakest_cefr: CEFRLevel
    delta_points: int
    recommendation_es: str


def score_to_cefr_band(score: float) -> CEFRLevel:
    """Convert a 0..1000 score into its corresponding CEFR band."""
    if score >= 834:
        return "C2"
    if score >= 667:
        return "C1"
    if score >= 501:
        return "B2"
    if score >= 334:
        return "B1"
    if score >= 167:
        return "A2"
    return "A1"


def compute_next_cat_difficulty(
    current_difficulty: int,
    *,
    is_correct: bool,
    response_time_ms: int = 4000,
    step_index: int = 0,
) -> tuple[int, int]:
    """Apply exact +80 / -80 adaptive jump and narrow confidence radius.

    Returns `(next_difficulty, confidence_radius_points)`.
    """
    if is_correct:
        # Fast accurate response (< 12s) jumps +80 pts; slower correct jumps +60 pts
        jump = CAT_STEP_DELTA if response_time_ms <= 12_000 else 60
        updated = min(MAX_CAT_SCORE, current_difficulty + jump)
    else:
        updated = max(MIN_CAT_SCORE, current_difficulty - CAT_STEP_DELTA)

    # Confidence interval narrows with every completed adaptive item
    confidence_radius = max(35, int(round(220 * (0.82 ** (step_index + 1)))))
    return updated, confidence_radius


def build_cat_oral_diagnostic_prompt(
    estimated_interactive_score: int,
    *,
    native_lang: str = "es",
) -> str:
    """Build the friendly 90-second oral diagnostic system instruction."""
    target_band = score_to_cefr_band(estimated_interactive_score)
    return (
        "You are the LEFT Fluent Diagnostic Voice Interviewer conducting a warm, "
        f"90-second placement conversation calibrated around {target_band} "
        f"({estimated_interactive_score}/1000).\n"
        "Rules:\n"
        "1. Ask 3 concise, progressive real-world questions (work/daily life -> past project -> opinion/trade-off).\n"
        f"2. If the learner freezes or asks in '{native_lang}', offer a brief, reassuring 1-line hint "
        "in Spanish without penalizing their confidence, then gently return to English.\n"
        "3. Never lecture grammar during the 90 seconds; observe listening accuracy, spoken fluency, "
        "turn-taking speed, and natural lexical range."
    )


async def select_adaptive_cat_item(
    db: AsyncSession,
    *,
    target_difficulty: int,
    excluded_item_ids: set[str],
    preferred_axes: tuple[str, ...] = ("grammar", "listening", "lexical_range"),
    step_index: int = 0,
) -> CATItemOut:
    """Select the closest-difficulty pre-validated item in 0 ms from `curriculum_nodes`."""
    nodes = await ensure_starter_curriculum_seeded(db)
    desired_axis = preferred_axes[step_index % len(preferred_axes)]

    candidates: list[tuple[int, int, CATItemOut]] = []
    for node in nodes:
        base_diff = LEVEL_ANCHOR_SCORES.get(node.cefr_level, 450)
        exercises = node.node_payload.get("exercises", [])
        for idx, ex in enumerate(exercises):
            item_id = str(ex["item_id"])
            if item_id in excluded_item_ids:
                continue
            # Restrict CAT interactive phase to fast, unambiguous item formats
            ex_type = str(ex["exercise_type"])
            if ex_type not in ("contextual_choice", "sentence_bridge", "listening_cloze", "active_recall_typing"):
                continue

            item_diff = min(960, max(80, base_diff + (idx - 3) * 18))
            axis_match_penalty = 0 if node.skill_focus == desired_axis else 35
            distance = abs(item_diff - target_difficulty) + axis_match_penalty

            cat_item = CATItemOut(
                item_id=item_id,
                node_slug=node.node_slug,
                cefr_level=node.cefr_level,  # type: ignore[arg-type]
                skill_axis=node.skill_focus,  # type: ignore[arg-type]
                difficulty_score=item_diff,
                exercise_type=ex_type,
                prompt_es=str(ex["prompt_es"]),
                prompt_en=str(ex["prompt_en"]),
                options=ex.get("options"),
                masked_sentence_en=ex.get("masked_sentence_en"),
                tts_sha256=str(ex["tts_sha256"]),
                tts_text=str(ex["tts_text"]),
            )
            candidates.append((distance, idx, cat_item))

    if not candidates:
        raise RuntimeError("No candidate CAT items available.")

    candidates.sort(key=lambda entry: (entry[0], entry[1]))
    return candidates[0][2]


async def evaluate_oral_sample_with_fast_model(
    transcript: str,
    *,
    baseline_score: int,
    gateway: GeminiGateway | None = None,
) -> OralDiagnosticEvaluationSchema:
    """Score the 90-second oral transcript via `GEMINI_FAST_MODEL` (with safe offline fallback)."""
    cleaned = transcript.strip()
    if not cleaned:
        # Conservative spoken estimate slightly below receptive baseline when skipped
        conservative = max(120, baseline_score - 90)
        return OralDiagnosticEvaluationSchema(
            listening_comprehension_score=baseline_score,
            spoken_fluency_score=conservative,
            grammar_control_score=baseline_score,
            lexical_range_score=max(120, baseline_score - 40),
            encouraging_summary_es=(
                "Calibración interactiva completada con éxito.\n"
                "Priorizaremos activación oral progresiva desde tu primera sesión."
            ),
        )

    gw = gateway or get_gemini_gateway()
    api_key = gw._settings.GEMINI_API_KEY
    if gw._settings.ENVIRONMENT in ("development", "test") and (
        api_key.startswith("REPLACE_WITH") or api_key.startswith("test-only")
    ):
        words = cleaned.split()
        word_bonus = min(180, len(words) * 6)
        rich_connectors = sum(
            1
            for token in ("although", "however", "despite", "whereas", "albeit", "actually", "since")
            if token in cleaned.lower()
        )
        spoken_est = max(140, min(940, baseline_score - 50 + word_bonus + rich_connectors * 35))
        return OralDiagnosticEvaluationSchema(
            listening_comprehension_score=min(950, baseline_score + 20),
            spoken_fluency_score=spoken_est,
            grammar_control_score=min(950, int((baseline_score + spoken_est) / 2)),
            lexical_range_score=min(950, spoken_est + rich_connectors * 25),
            encouraging_summary_es=(
                "Buena claridad comunicativa inicial detectada en la muestra diagnóstica.\n"
                "Ajustamos tus sesiones 70/30 para equilibrar comprensión y fluidez oral."
            ),
        )

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=OralDiagnosticEvaluationSchema,
        system_instruction=(
            "Evaluate this 90-second English placement interview transcript from a native Spanish speaker. "
            "Assign 0..1000 scores aligned with CEFR (A1:0-166, A2:167-333, B1:334-500, B2:501-666, "
            "C1:667-833, C2:834-1000) and write a 2-line encouraging summary in Spanish."
        ),
        temperature=0.1,
    )
    response = await gw.client.aio.models.generate_content(
        model=gw.fast_model,
        contents=f"Interactive baseline: {baseline_score}/1000\nLearner transcript:\n{cleaned}",
        config=config,
    )
    if not response.text:
        raise RuntimeError("Empty CAT oral evaluation response from Gemini.")
    return OralDiagnosticEvaluationSchema.model_validate_json(response.text)


def compute_cat_vectors_and_asymmetries(
    trace: list[CATTraceEntry],
    oral_eval: OralDiagnosticEvaluationSchema,
) -> tuple[dict[str, int], CEFRLevel, list[SkillAsymmetryOut]]:
    """Synthesize the 5 exact `0..1000` skill vectors, CEFR level, and skill asymmetries."""
    final_anchor = trace[-1].resulting_difficulty if trace else INITIAL_CAT_DIFFICULTY

    def _axis_estimate(axis_name: str, fallback: int) -> int:
        axis_steps = [t for t in trace if t.skill_axis == axis_name]
        if not axis_steps:
            return fallback
        weighted = int(round(0.65 * axis_steps[-1].resulting_difficulty + 0.35 * final_anchor))
        return max(0, min(1000, weighted))

    grammar_raw = _axis_estimate("grammar", final_anchor)
    listening_raw = _axis_estimate("listening", final_anchor)
    lexical_raw = _axis_estimate("lexical_range", final_anchor)

    vectors: dict[str, int] = {
        "listening": int(round(0.55 * listening_raw + 0.45 * oral_eval.listening_comprehension_score)),
        "speaking": int(oral_eval.spoken_fluency_score),
        "writing": int(round(0.60 * grammar_raw + 0.40 * lexical_raw)),
        "grammar": int(round(0.70 * grammar_raw + 0.30 * oral_eval.grammar_control_score)),
        "lexical_range": int(round(0.65 * lexical_raw + 0.35 * oral_eval.lexical_range_score)),
    }
    for k, v in vectors.items():
        vectors[k] = max(50, min(1000, v))

    # Weighted composite slightly penalizing severe productive bottlenecks
    composite = (
        vectors["listening"] * 0.18
        + vectors["speaking"] * 0.28
        + vectors["writing"] * 0.24
        + vectors["grammar"] * 0.15
        + vectors["lexical_range"] * 0.15
    )
    cefr = score_to_cefr_band(composite)

    strongest_axis = max(vectors, key=lambda k: vectors[k])
    weakest_axis = min(vectors, key=lambda k: vectors[k])
    delta = vectors[strongest_axis] - vectors[weakest_axis]

    asymmetries: list[SkillAsymmetryOut] = []
    if delta >= 110:
        asymmetries.append(
            SkillAsymmetryOut(
                strongest_axis=strongest_axis,
                strongest_score=vectors[strongest_axis],
                strongest_cefr=score_to_cefr_band(vectors[strongest_axis]),
                weakest_axis=weakest_axis,
                weakest_score=vectors[weakest_axis],
                weakest_cefr=score_to_cefr_band(vectors[weakest_axis]),
                delta_points=delta,
                recommendation_es=(
                    f"Detectamos brecha de {delta} pts entre {strongest_axis} "
                    f"({score_to_cefr_band(vectors[strongest_axis])}) y {weakest_axis} "
                    f"({score_to_cefr_band(vectors[weakest_axis])}). Priorizaremos {weakest_axis} en tu 30% de fricción."
                ),
            )
        )

    return vectors, cefr, asymmetries


async def persist_cat_placement_results(
    db: AsyncSession,
    *,
    user_id: object,
    skill_vector: SkillVector,
    vectors: dict[str, int],
    cefr_level: CEFRLevel,
    asymmetries: list[SkillAsymmetryOut],
    duration_seconds: int = 240,
) -> int:
    """Persist calibrated `skill_vectors`, mark surpassed nodes in `srs_items`, and log CAT session."""
    now = datetime.now(UTC)
    skill_vector.listening = vectors["listening"]
    skill_vector.speaking = vectors["speaking"]
    skill_vector.writing = vectors["writing"]
    skill_vector.grammar = vectors["grammar"]
    skill_vector.lexical_range = vectors["lexical_range"]
    skill_vector.cefr_level = cefr_level
    skill_vector.weekly_history = [
        *list(skill_vector.weekly_history or []),
        {
            "recorded_at": now.isoformat(),
            "source": "diagnostic_cat",
            "cefr_level": cefr_level,
            **vectors,
        },
    ]
    skill_vector.updated_at = now

    # Mark lower-band curriculum nodes as passively surpassed so user never repeats trivial A1 drills
    band_order = ["A1", "A2", "B1", "B2", "C1", "C2"]
    achieved_idx = band_order.index(cefr_level)
    surpassed_bands = set(band_order[:achieved_idx])

    surpassed_nodes_count = 0
    if surpassed_bands:
        nodes = await ensure_starter_curriculum_seeded(db)
        existing_keys = set(
            (
                await db.execute(
                    select(SRSItem.item_key).where(SRSItem.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        for node in nodes:
            if node.cefr_level not in surpassed_bands:
                continue
            surpassed_nodes_count += 1
            first_ex = (node.node_payload.get("exercises") or [None])[0]
            if first_ex and first_ex["item_id"] not in existing_keys:
                db.add(
                    SRSItem(
                        user_id=user_id,  # type: ignore[arg-type]
                        curriculum_node_id=node.id,
                        item_key=str(first_ex["item_id"]),
                        item_data={
                            "prompt_en": str(first_ex["tts_text"]),
                            "target_lexeme": str(first_ex["target_lexeme"]),
                            "grammar_tag": str(first_ex["grammar_tag"]),
                            "explanation_es": str(first_ex["explanation_es"]),
                        },
                        stability=21.0,
                        difficulty=3.5,
                        scheduled_days=21,
                        reps=1,
                        lapses=0,
                        state="review",
                        last_review=now,
                        next_review=now,
                        passive_recognized=True,
                        passive_recognized_at=now,
                        written_verified=True,
                        written_verified_at=now,
                        spoken_verified=False,
                    )
                )

    db.add(
        SessionLog(
            user_id=user_id,  # type: ignore[arg-type]
            session_type="diagnostic_cat",
            duration_seconds=duration_seconds,
            summary_payload={
                "cefr_level": cefr_level,
                "vectors": vectors,
                "surpassed_nodes_count": surpassed_nodes_count,
                "asymmetries": [a.model_dump() for a in asymmetries],
            },
            started_at=now,
            completed_at=now,
        )
    )
    await db.commit()
    await db.refresh(skill_vector)
    return surpassed_nodes_count
