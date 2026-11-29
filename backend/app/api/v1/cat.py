"""CAT Adaptive Placement Endpoints (`/api/v1/cat/*`)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.cat_evaluator import (
    INITIAL_CAT_DIFFICULTY,
    CATItemOut,
    CATTraceEntry,
    SkillAsymmetryOut,
    build_cat_oral_diagnostic_prompt,
    compute_cat_vectors_and_asymmetries,
    compute_next_cat_difficulty,
    evaluate_oral_sample_with_fast_model,
    persist_cat_placement_results,
    select_adaptive_cat_item,
)
from app.api.v1.deps import get_current_user
from app.api.v1.practice import evaluate_exercise_submission
from app.core.database import get_db
from app.models.entities import SkillVector, User
from app.schemas.api import CEFRLevel, SkillVectorOut
from app.services.curriculum_catalog import get_validated_curriculum_catalog

router = APIRouter(prefix="/cat", tags=["cat"])

TARGET_INTERACTIVE_ITEMS: int = 8


class CATStartResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase: Literal["interactive"] = "interactive"
    step_index: int = 0
    total_interactive_items: int = TARGET_INTERACTIVE_ITEMS
    current_difficulty: int = INITIAL_CAT_DIFFICULTY
    confidence_radius: int = 220
    next_item: CATItemOut


class CATStepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    user_answer: str = Field(..., max_length=500)
    response_time_ms: int = Field(default=4000, ge=0, le=300_000)
    current_difficulty: int = Field(default=INITIAL_CAT_DIFFICULTY, ge=0, le=1000)
    trace: list[CATTraceEntry] = Field(default_factory=list, max_length=15)


class CATStepResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase: Literal["interactive", "oral_interview"]
    is_correct: bool
    canonical_answer: str
    step_index: int
    total_interactive_items: int
    current_difficulty: int
    confidence_radius: int
    trace: list[CATTraceEntry]
    next_item: CATItemOut | None = None
    oral_prompt_en: str | None = None
    oral_system_instruction: str | None = None


class CATFinalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace: list[CATTraceEntry] = Field(..., min_length=1, max_length=20)
    oral_transcript: str = Field(default="", max_length=4000)
    duration_seconds: int = Field(default=240, ge=10, le=1800)


class CATFinalizeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cefr_level: CEFRLevel
    skill_vector: SkillVectorOut
    asymmetries: list[SkillAsymmetryOut]
    surpassed_nodes_marked: int
    encouraging_summary_es: str


def _find_catalog_exercise(item_id: str):
    for node in get_validated_curriculum_catalog():
        for ex in node.exercises:
            if ex.item_id == item_id:
                return node, ex
    return None, None


@router.post("/start", response_model=CATStartResponse)
async def start_cat_placement(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CATStartResponse:
    """Start the 4-minute CAT adaptive diagnostic at anchor difficulty 450 (A2+/B1-)."""
    first_item = await select_adaptive_cat_item(
        db,
        target_difficulty=INITIAL_CAT_DIFFICULTY,
        excluded_item_ids=set(),
        step_index=0,
    )
    return CATStartResponse(next_item=first_item)


@router.post("/step", response_model=CATStepResponse)
async def submit_cat_step(
    payload: CATStepRequest,
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CATStepResponse:
    """Evaluate adaptive item, jump +80 / -80 pts, narrow confidence interval, and serve next."""
    node, exercise = _find_catalog_exercise(payload.item_id)
    if node is None or exercise is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"CAT item '{payload.item_id}' not found.",
        )

    is_correct = evaluate_exercise_submission(exercise, payload.user_answer)
    step_idx = len(payload.trace)
    next_diff, conf_radius = compute_next_cat_difficulty(
        payload.current_difficulty,
        is_correct=is_correct,
        response_time_ms=payload.response_time_ms,
        step_index=step_idx,
    )

    new_trace = [
        *payload.trace,
        CATTraceEntry(
            item_id=payload.item_id,
            skill_axis=node.skill_focus,
            item_difficulty=payload.current_difficulty,
            is_correct=is_correct,
            response_time_ms=payload.response_time_ms,
            resulting_difficulty=next_diff,
        ),
    ]

    if len(new_trace) >= TARGET_INTERACTIVE_ITEMS:
        oral_sys = build_cat_oral_diagnostic_prompt(next_diff)
        return CATStepResponse(
            phase="oral_interview",
            is_correct=is_correct,
            canonical_answer=exercise.canonical_answer,
            step_index=len(new_trace),
            total_interactive_items=TARGET_INTERACTIVE_ITEMS,
            current_difficulty=next_diff,
            confidence_radius=conf_radius,
            trace=new_trace,
            oral_prompt_en=(
                "In 60–90 seconds, tell me briefly about a recent project or challenge at work "
                "(or in your daily routine) and one trade-off you had to manage."
            ),
            oral_system_instruction=oral_sys,
        )

    excluded = {t.item_id for t in new_trace}
    next_item = await select_adaptive_cat_item(
        db,
        target_difficulty=next_diff,
        excluded_item_ids=excluded,
        step_index=len(new_trace),
    )

    return CATStepResponse(
        phase="interactive",
        is_correct=is_correct,
        canonical_answer=exercise.canonical_answer,
        step_index=len(new_trace),
        total_interactive_items=TARGET_INTERACTIVE_ITEMS,
        current_difficulty=next_diff,
        confidence_radius=conf_radius,
        trace=new_trace,
        next_item=next_item,
    )


@router.post("/finalize", response_model=CATFinalizeResponse)
async def finalize_cat_placement(
    payload: CATFinalizeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CATFinalizeResponse:
    """Finalize CAT (interactive + 90s oral), persist 5 skill_vectors, and mark surpassed nodes."""
    skill_vec = current_user.skill_vector
    if skill_vec is None:
        skill_vec = SkillVector(
            user_id=current_user.id,
            listening=0,
            speaking=0,
            writing=0,
            grammar=0,
            lexical_range=0,
            cefr_level="A1",
            weekly_history=[],
        )
        db.add(skill_vec)
        await db.flush()

    baseline_score = payload.trace[-1].resulting_difficulty
    oral_eval = await evaluate_oral_sample_with_fast_model(
        payload.oral_transcript,
        baseline_score=baseline_score,
    )
    vectors, cefr_level, asymmetries = compute_cat_vectors_and_asymmetries(
        payload.trace,
        oral_eval,
    )

    surpassed_count = await persist_cat_placement_results(
        db,
        user_id=current_user.id,
        skill_vector=skill_vec,
        vectors=vectors,
        cefr_level=cefr_level,
        asymmetries=asymmetries,
        duration_seconds=payload.duration_seconds,
    )

    return CATFinalizeResponse(
        cefr_level=cefr_level,
        skill_vector=SkillVectorOut.model_validate(skill_vec),
        asymmetries=asymmetries,
        surpassed_nodes_marked=surpassed_count,
        encouraging_summary_es=oral_eval.encouraging_summary_es,
    )
