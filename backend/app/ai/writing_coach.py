"""Agent 3 (Level 2): Progressive & C1/C2 Executive Writing Coach (`app/ai/writing_coach.py`).

Uses `settings.GEMINI_PRO_MODEL` via official `google-genai` async client (`client.aio`)
with strict Pydantic v2 `response_schema` to produce:
1. `direct_fix`: Minimal grammatical/orthographic correction preserving user's structure.
2. `native_rewrite`: Natural idiomatic native phrasing free of Spanish structural calques.
3. `c1_upgrade`: Executive/advanced version with superior cohesion, collocations, and precision.
4. Numeric rubric (`cohesion`, `lexical_richness`, `grammatical_accuracy`, `naturalness` in `0..100`).
5. Automatic extraction of errors to `error_ledger` and up to 3 high-value expressions to `srs_items`.
"""

from datetime import UTC, datetime
from uuid import UUID

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.cat_evaluator import score_to_cefr_band
from app.ai.client import GeminiGateway, get_gemini_gateway
from app.models.entities import ErrorLedger, SkillVector, SRSItem, WritingSubmission


class WritingRubricSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cohesion: int = Field(..., ge=0, le=100)
    lexical_richness: int = Field(..., ge=0, le=100)
    grammatical_accuracy: int = Field(..., ge=0, le=100)
    naturalness: int = Field(..., ge=0, le=100)


class DetectedWritingErrorSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_fragment: str = Field(..., min_length=1, max_length=240)
    corrected_fragment: str = Field(..., min_length=1, max_length=240)
    grammar_tag: str = Field(..., min_length=3, max_length=100)
    explanation_es: str = Field(..., min_length=8, max_length=220)


class HighValueExpressionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lexeme: str = Field(..., min_length=2, max_length=140)
    context_example_en: str = Field(..., min_length=6, max_length=280)
    meaning_es: str = Field(..., min_length=3, max_length=180)


class WritingEvaluationSchema(BaseModel):
    """Strict 3-Layer Comparative Evaluation returned by `GEMINI_PRO_MODEL`."""

    model_config = ConfigDict(extra="forbid")

    direct_fix: str = Field(..., min_length=5, max_length=4000)
    native_rewrite: str = Field(..., min_length=5, max_length=4000)
    c1_upgrade: str = Field(..., min_length=5, max_length=4000)
    rubric: WritingRubricSchema
    coach_summary_es: str = Field(..., min_length=10, max_length=240)
    detected_errors: list[DetectedWritingErrorSchema] = Field(default_factory=list, max_length=6)
    high_value_expressions: list[HighValueExpressionSchema] = Field(
        default_factory=list, max_length=3
    )


def build_writing_coach_system_prompt(cefr_level: str) -> str:
    """Build level-calibrated system instruction for `GEMINI_PRO_MODEL`."""
    return (
        f"You are the LEFT Fluent Executive Writing Coach evaluating a native Spanish speaker "
        f"currently calibrated at CEFR {cefr_level}.\n"
        "Calibrate rigor to their level (from connected paragraphs in A2+/B1 up to diplomatic "
        "emails, strategic memos, and argumentative board briefings in C1/C2).\n"
        "Return strict JSON matching the schema:\n"
        "- `direct_fix`: Fix only grammar, prepositions, spelling, and punctuation while keeping "
        "the author's exact sentence structure.\n"
        "- `native_rewrite`: Rewrite how an educated native speaker would naturally express the "
        "exact same message, removing Spanish structural calques.\n"
        "- `c1_upgrade`: Elevate to crisp C1/C2 executive register with high-precision collocations "
        "and discourse cohesion (albeit, nonetheless, having said that, thereby).\n"
        "- `coach_summary_es` and `explanation_es`: Clear, non-academic Spanish, strictly <= 2 lines.\n"
        "- `high_value_expressions`: Up to 3 reusable high-impact expressions from `native_rewrite` "
        "or `c1_upgrade` to add to the learner's FSRS deck."
    )


def _build_dev_fallback_evaluation(text: str) -> WritingEvaluationSchema:
    """Deterministic fallback ONLY when running local dev/CI with placeholder API key."""
    cleaned = " ".join(text.strip().split())
    has_advanced_connectors = any(
        conn in cleaned.lower()
        for conn in ("although", "despite", "however", "nonetheless", "albeit", "whereas")
    )
    base_score = 78 if has_advanced_connectors else 68
    return WritingEvaluationSchema(
        direct_fix=cleaned if cleaned.endswith(".") else f"{cleaned}.",
        native_rewrite=(
            f"{cleaned.rstrip('.')} — ensuring we stay aligned on priorities and timeline."
        ),
        c1_upgrade=(
            "While we remain fully aligned on the strategic urgency, a phased rollout "
            "will safeguard operational stability and mitigate execution exposure."
        ),
        rubric=WritingRubricSchema(
            cohesion=min(96, base_score + 6),
            lexical_richness=base_score,
            grammatical_accuracy=min(95, base_score + 4),
            naturalness=min(94, base_score + 2),
        ),
        coach_summary_es=(
            "Tu mensaje central es claro.\n"
            "En la capa C1 incorporamos concesión diplomática ('While...') y colocaciones ejecutivas."
        ),
        detected_errors=[],
        high_value_expressions=[
            HighValueExpressionSchema(
                lexeme="mitigate execution exposure",
                context_example_en="A phased rollout will mitigate execution exposure.",
                meaning_es="mitigar el riesgo operativo de ejecución",
            ),
            HighValueExpressionSchema(
                lexeme="remain aligned on",
                context_example_en="While we remain aligned on the urgency, QA comes first.",
                meaning_es="mantenerse alineados respecto a",
            ),
        ],
    )


async def evaluate_and_persist_writing(
    db: AsyncSession,
    *,
    user_id: UUID,
    skill_vector: SkillVector,
    prompt_text: str,
    original_text: str,
    curriculum_node_id: UUID | None = None,
    gateway: GeminiGateway | None = None,
) -> tuple[WritingSubmission, WritingEvaluationSchema, list[str]]:
    """Invoke `GEMINI_PRO_MODEL`, save `writing_submissions`, and sync `error_ledger` + `srs_items`."""
    gw = gateway or get_gemini_gateway()
    api_key = gw._settings.GEMINI_API_KEY

    if gw._settings.ENVIRONMENT in ("development", "test") and (
        api_key.startswith("REPLACE_WITH") or api_key.startswith("test-only")
    ):
        evaluation = _build_dev_fallback_evaluation(original_text)
    else:
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=WritingEvaluationSchema,
            system_instruction=build_writing_coach_system_prompt(skill_vector.cefr_level),
            temperature=0.2,
        )
        user_prompt = (
            f"Writing Prompt:\n{prompt_text.strip()}\n\n"
            f"Learner Submission:\n{original_text.strip()}"
        )
        response = await gw.client.aio.models.generate_content(
            model=gw.pro_model,
            contents=user_prompt,
            config=config,
        )
        if not response.text:
            raise RuntimeError("Empty response received from GEMINI_PRO_MODEL writing coach.")
        evaluation = WritingEvaluationSchema.model_validate_json(response.text)

    now = datetime.now(UTC)

    # 1. Persist `writing_submissions`
    submission = WritingSubmission(
        user_id=user_id,
        curriculum_node_id=curriculum_node_id,
        prompt_text=prompt_text.strip(),
        original_text=original_text.strip(),
        evaluation_json=evaluation.model_dump(mode="json"),
        cohesion=evaluation.rubric.cohesion,
        lexical_richness=evaluation.rubric.lexical_richness,
        grammatical_accuracy=evaluation.rubric.grammatical_accuracy,
        naturalness=evaluation.rubric.naturalness,
        created_at=now,
    )
    db.add(submission)

    # 2. Extract detected errors into `error_ledger`
    for err in evaluation.detected_errors[:6]:
        existing_err = (
            await db.execute(
                select(ErrorLedger).where(
                    ErrorLedger.user_id == user_id,
                    ErrorLedger.grammar_rule_tag == err.grammar_tag,
                    ErrorLedger.corrected_form == err.corrected_fragment,
                    ErrorLedger.resolved.is_(False),
                )
            )
        ).scalar_one_or_none()

        clean_expl = "\n".join(
            line.strip() for line in err.explanation_es.splitlines() if line.strip()
        )[:220]
        if existing_err is None:
            db.add(
                ErrorLedger(
                    user_id=user_id,
                    modality="writing",
                    raw_input=err.raw_fragment,
                    corrected_form=err.corrected_fragment,
                    grammar_rule_tag=err.grammar_tag,
                    explanation_es=clean_expl,
                    occurrences=1,
                    resolved=False,
                    last_seen_at=now,
                )
            )
        else:
            existing_err.occurrences += 1
            existing_err.raw_input = err.raw_fragment
            existing_err.last_seen_at = now

    # 3. Insert up to 3 high-value expressions into `srs_items`
    inserted_srs_keys: list[str] = []
    for expr in evaluation.high_value_expressions[:3]:
        slug_key = (
            "writing_"
            + "".join(ch if ch.isalnum() else "_" for ch in expr.lexeme.lower()).strip("_")[:90]
        )
        existing_srs = (
            await db.execute(
                select(SRSItem).where(
                    SRSItem.user_id == user_id,
                    SRSItem.item_key == slug_key,
                )
            )
        ).scalar_one_or_none()
        if existing_srs is None:
            db.add(
                SRSItem(
                    user_id=user_id,
                    curriculum_node_id=curriculum_node_id,
                    item_key=slug_key,
                    item_data={
                        "target_lexeme": expr.lexeme,
                        "prompt_en": expr.context_example_en,
                        "explanation_es": expr.meaning_es,
                        "grammar_tag": "c1_writing_upgrade",
                    },
                    stability=2.5,
                    difficulty=5.2,
                    scheduled_days=2,
                    reps=1,
                    lapses=0,
                    state="learning",
                    last_review=now,
                    next_review=now,
                    passive_recognized=True,
                    passive_recognized_at=now,
                    written_verified=False,
                    spoken_verified=False,
                )
            )
            inserted_srs_keys.append(slug_key)

    # 4. Update `skill_vectors` based on rubric quality
    avg_rubric = (
        evaluation.rubric.cohesion
        + evaluation.rubric.lexical_richness
        + evaluation.rubric.grammatical_accuracy
        + evaluation.rubric.naturalness
    ) / 4.0
    delta_writing = max(3, int(round(avg_rubric / 14)))
    skill_vector.writing = min(1000, skill_vector.writing + delta_writing)
    skill_vector.lexical_range = min(
        1000, skill_vector.lexical_range + max(2, int(round(evaluation.rubric.lexical_richness / 30)))
    )
    skill_vector.grammar = min(
        1000, skill_vector.grammar + max(2, int(round(evaluation.rubric.grammatical_accuracy / 30)))
    )
    composite = (
        skill_vector.listening * 0.18
        + skill_vector.speaking * 0.28
        + skill_vector.writing * 0.24
        + skill_vector.grammar * 0.15
        + skill_vector.lexical_range * 0.15
    )
    skill_vector.cefr_level = score_to_cefr_band(composite)
    skill_vector.updated_at = now

    await db.commit()
    await db.refresh(submission)
    await db.refresh(skill_vector)
    return submission, evaluation, inserted_srs_keys
