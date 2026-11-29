"""Interactive Micro-Exercise Execution & SHA-256 TTS Endpoints (Phase 2).

Endpoints:
- `GET  /api/v1/practice/nodes`: List all 36 A1-C2 curriculum nodes in 0 ms.
- `GET  /api/v1/practice/nodes/{node_id}`: Fetch full node + exercises by UUID or `node_slug`.
- `POST /api/v1/practice/submit-item`: Real-time evaluation updating `srs_items` (FSRS +
  Triple Mastery `passive_recognized` / `written_verified`), `skill_vectors`, and `error_ledger`.
- `POST /api/v1/practice/complete-session`: Atomic completion logging (`express_5m`,
  `standard_10m`, `immersion_20m_plus`, or `early_exit_1m` "Cerrar sesión en 1 min").
- `GET  /api/v1/tts/{sha256_hash}`: Permanent SHA-256 cached TTS audio delivery.
"""

from datetime import UTC, datetime, timedelta
import re
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import rate_limit_tts
from app.models.entities import (
    CurriculumNode,
    ErrorLedger,
    SessionLog,
    SkillVector,
    SRSItem,
    User,
)
from app.schemas.api import CEFRLevel, SkillVectorOut
from app.schemas.curriculum import CurriculumExerciseSchema, CurriculumNodeSchema
from app.services.curriculum_catalog import (
    ensure_starter_curriculum_seeded,
    get_tts_hash_lookup,
)
from app.services.fsrs import (
    FSRSCardState,
    FSRSScheduler,
    MasteryModality,
    Rating,
    SRSState,
)
from app.services.tts_cache import TTSCacheService

practice_router = APIRouter(prefix="/practice", tags=["practice"])
tts_router = APIRouter(prefix="/tts", tags=["tts"])

_fsrs = FSRSScheduler()

_CONTRACTION_MAP: tuple[tuple[str, str], ...] = (
    ("i'm", "i am"),
    ("you're", "you are"),
    ("we're", "we are"),
    ("they're", "they are"),
    ("it's", "it is"),
    ("that's", "that is"),
    ("there's", "there is"),
    ("i've", "i have"),
    ("we've", "we have"),
    ("you've", "you have"),
    ("they've", "they have"),
    ("i'll", "i will"),
    ("we'll", "we will"),
    ("you'll", "you will"),
    ("i'd", "i would"),
    ("we'd", "we would"),
    ("don't", "do not"),
    ("doesn't", "does not"),
    ("didn't", "did not"),
    ("can't", "cannot"),
    ("won't", "will not"),
    ("isn't", "is not"),
    ("aren't", "are not"),
    ("wasn't", "was not"),
    ("weren't", "were not"),
    ("haven't", "have not"),
    ("hasn't", "has not"),
    ("hadn't", "had not"),
    ("wouldn't", "would not"),
    ("should've", "should have"),
    ("could've", "could have"),
    ("would've", "would have"),
    ("must've", "must have"),
)


def normalize_answer_for_match(raw: str) -> str:
    """Normalize user input for deterministic, contraction-aware comparison."""
    text = raw.strip().lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[.?!,;:\"“”]+$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    for short, expanded in _CONTRACTION_MAP:
        text = re.sub(rf"\b{re.escape(short)}\b", expanded, text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def evaluate_exercise_submission(
    exercise: CurriculumExerciseSchema,
    user_answer: str,
) -> bool:
    """Evaluate a learner's answer against canonical and accepted variants in 0 ms."""
    candidate = normalize_answer_for_match(user_answer)
    if not candidate:
        return False

    valid_pool = [exercise.canonical_answer, *exercise.accepted_answers]
    for valid in valid_pool:
        if candidate == normalize_answer_for_match(valid):
            return True
    return False


def score_to_cefr(composite_score: float) -> CEFRLevel:
    """Map composite 0..1000 vector score to CEFR band (`SPEC.md` §4.2)."""
    if composite_score >= 834:
        return "C2"
    if composite_score >= 667:
        return "C1"
    if composite_score >= 501:
        return "B2"
    if composite_score >= 334:
        return "B1"
    if composite_score >= 167:
        return "A2"
    return "A1"


class NodeSummaryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    node_slug: str
    cefr_level: CEFRLevel
    skill_focus: str
    order_index: int
    domain: str
    title: str
    summary_es: str
    exercise_count: int


class NodeDetailOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    node: CurriculumNodeSchema


class SubmitItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(..., min_length=3, max_length=120)
    item_id: str = Field(..., min_length=3, max_length=100)
    user_answer: str = Field(..., max_length=600)
    response_time_ms: int | None = Field(default=None, ge=0, le=600_000)


class SubmitItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_correct: bool
    item_id: str
    exercise_type: str
    canonical_answer: str
    explanation_es: str
    target_lexeme: str
    grammar_tag: str
    verified_modality: Literal["passive", "written"]
    srs_state: str
    stability: float
    scheduled_days: int
    passive_recognized: bool
    written_verified: bool
    spoken_verified: bool
    error_logged: bool
    error_occurrences: int
    skill_vector: SkillVectorOut


class CompleteSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_type: Literal[
        "express_5m",
        "standard_10m",
        "immersion_20m_plus",
        "early_exit_1m",
    ]
    duration_seconds: int = Field(..., ge=1, le=10800)
    items_completed: int = Field(default=0, ge=0)
    correct_count: int = Field(default=0, ge=0)
    node_slug: str | None = None


class CompleteSessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_log_id: UUID
    session_type: str
    duration_seconds: int
    completed_at: datetime


async def _resolve_node(db: AsyncSession, node_identifier: str) -> CurriculumNode:
    await ensure_starter_curriculum_seeded(db)
    stmt = select(CurriculumNode)
    try:
        parsed_uuid = UUID(node_identifier)
        stmt = stmt.where(CurriculumNode.id == parsed_uuid)
    except ValueError:
        stmt = stmt.where(CurriculumNode.node_slug == node_identifier)

    node = (await db.execute(stmt)).scalar_one_or_none()
    if node is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Curriculum node '{node_identifier}' not found.",
        )
    return node


def get_tts_cache_service() -> TTSCacheService:
    return TTSCacheService()


@practice_router.get("/nodes", response_model=list[NodeSummaryOut])
async def list_curriculum_nodes(
    db: Annotated[AsyncSession, Depends(get_db)],
    cefr_level: Annotated[CEFRLevel | None, Query()] = None,
) -> list[NodeSummaryOut]:
    """List pre-generated curriculum nodes in 0 ms (optionally filtered by CEFR level)."""
    nodes = await ensure_starter_curriculum_seeded(db)
    summaries: list[NodeSummaryOut] = []
    for row in nodes:
        if cefr_level and row.cefr_level != cefr_level:
            continue
        payload: dict[str, Any] = row.node_payload
        summaries.append(
            NodeSummaryOut(
                id=row.id,
                node_slug=row.node_slug,
                cefr_level=row.cefr_level,  # type: ignore[arg-type]
                skill_focus=row.skill_focus,
                order_index=row.order_index,
                domain=str(payload.get("domain", "general")),
                title=row.title,
                summary_es=str(payload.get("summary_es", row.title)),
                exercise_count=len(payload.get("exercises", [])),
            )
        )
    return summaries


@practice_router.get("/nodes/{node_id}", response_model=NodeDetailOut)
async def get_practice_node(
    node_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NodeDetailOut:
    """Deliver a full pre-validated curriculum node + exercises in milliseconds."""
    row = await _resolve_node(db, node_id)
    validated_node = CurriculumNodeSchema.model_validate(row.node_payload)
    return NodeDetailOut(id=row.id, node=validated_node)


@practice_router.post("/submit-item", response_model=SubmitItemResponse)
async def submit_practice_item(
    payload: SubmitItemRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubmitItemResponse:
    """Evaluate exercise answer in real time and update FSRS, SkillVector, and ErrorLedger."""
    node_row = await _resolve_node(db, payload.node_id)
    node_schema = CurriculumNodeSchema.model_validate(node_row.node_payload)

    exercise = next(
        (ex for ex in node_schema.exercises if ex.item_id == payload.item_id),
        None,
    )
    if exercise is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Exercise item '{payload.item_id}' not found in node '{node_row.node_slug}'.",
        )

    is_correct = evaluate_exercise_submission(exercise, payload.user_answer)

    # Determine verification channel: direct typing -> WRITTEN, choice/bridge -> PASSIVE
    is_written_exercise = exercise.exercise_type in (
        "guided_rewrite",
        "active_recall_typing",
        "listening_cloze",
    )
    modality = MasteryModality.WRITTEN if is_written_exercise else MasteryModality.PASSIVE
    verified_channel: Literal["passive", "written"] = (
        "written" if is_written_exercise else "passive"
    )

    now = datetime.now(UTC)

    # 1. Load or create SRSItem for (user_id, item_key=exercise.item_id)
    srs_row = (
        await db.execute(
            select(SRSItem).where(
                SRSItem.user_id == current_user.id,
                SRSItem.item_key == exercise.item_id,
            )
        )
    ).scalar_one_or_none()

    if srs_row is None:
        card_state = FSRSCardState()
    else:
        last_rev = srs_row.last_review
        if last_rev is not None and last_rev.tzinfo is None:
            last_rev = last_rev.replace(tzinfo=UTC)
        next_rev = srs_row.next_review
        if next_rev.tzinfo is None:
            next_rev = next_rev.replace(tzinfo=UTC)

        card_state = FSRSCardState(
            stability=srs_row.stability,
            difficulty=srs_row.difficulty,
            elapsed_days=srs_row.elapsed_days,
            scheduled_days=srs_row.scheduled_days,
            reps=srs_row.reps,
            lapses=srs_row.lapses,
            state=SRSState(srs_row.state),
            last_review=last_rev,
            next_review=next_rev,
            passive_recognized=srs_row.passive_recognized,
            passive_recognized_at=srs_row.passive_recognized_at,
            written_verified=srs_row.written_verified,
            written_verified_at=srs_row.written_verified_at,
            spoken_verified=srs_row.spoken_verified,
            spoken_verified_at=srs_row.spoken_verified_at,
        )

    rating = (
        Rating.EASY
        if (is_correct and payload.response_time_ms is not None and payload.response_time_ms < 4500)
        else (Rating.GOOD if is_correct else Rating.AGAIN)
    )
    updated_card = _fsrs.review(card_state, rating, modality=modality, now=now)

    item_metadata = {
        "prompt_en": exercise.tts_text,
        "target_lexeme": exercise.target_lexeme,
        "grammar_tag": exercise.grammar_tag,
        "explanation_es": exercise.explanation_es,
        "tts_sha256": exercise.tts_sha256,
    }

    if srs_row is None:
        srs_row = SRSItem(
            user_id=current_user.id,
            curriculum_node_id=node_row.id,
            item_key=exercise.item_id,
            item_data=item_metadata,
            stability=updated_card.stability,
            difficulty=updated_card.difficulty,
            elapsed_days=updated_card.elapsed_days,
            scheduled_days=updated_card.scheduled_days,
            reps=updated_card.reps,
            lapses=updated_card.lapses,
            state=str(updated_card.state),
            last_review=updated_card.last_review,
            next_review=updated_card.next_review or now,
            passive_recognized=updated_card.passive_recognized,
            passive_recognized_at=updated_card.passive_recognized_at,
            written_verified=updated_card.written_verified,
            written_verified_at=updated_card.written_verified_at,
            spoken_verified=updated_card.spoken_verified,
            spoken_verified_at=updated_card.spoken_verified_at,
        )
        db.add(srs_row)
    else:
        srs_row.item_data = item_metadata
        srs_row.stability = updated_card.stability
        srs_row.difficulty = updated_card.difficulty
        srs_row.elapsed_days = updated_card.elapsed_days
        srs_row.scheduled_days = updated_card.scheduled_days
        srs_row.reps = updated_card.reps
        srs_row.lapses = updated_card.lapses
        srs_row.state = str(updated_card.state)
        srs_row.last_review = updated_card.last_review
        srs_row.next_review = updated_card.next_review or now
        srs_row.passive_recognized = updated_card.passive_recognized
        srs_row.passive_recognized_at = updated_card.passive_recognized_at
        srs_row.written_verified = updated_card.written_verified
        srs_row.written_verified_at = updated_card.written_verified_at
        srs_row.spoken_verified = updated_card.spoken_verified
        srs_row.spoken_verified_at = updated_card.spoken_verified_at

    # 2. Update SkillVector micro-progress on hit OR log/increment ErrorLedger on miss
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

    error_logged = False
    error_occurrences = 0

    if is_correct:
        focus_axis = node_schema.skill_focus
        current_val = getattr(skill_vec, focus_axis, 0)
        setattr(skill_vec, focus_axis, min(1000, current_val + 4))
        if is_written_exercise:
            skill_vec.writing = min(1000, skill_vec.writing + 3)
        skill_vec.grammar = min(1000, skill_vec.grammar + 2)
        skill_vec.lexical_range = min(1000, skill_vec.lexical_range + 2)

        composite = (
            skill_vec.listening * 0.18
            + skill_vec.speaking * 0.27
            + skill_vec.writing * 0.25
            + skill_vec.grammar * 0.15
            + skill_vec.lexical_range * 0.15
        )
        skill_vec.cefr_level = score_to_cefr(composite)
        skill_vec.updated_at = now
    else:
        error_logged = True
        existing_err = (
            await db.execute(
                select(ErrorLedger).where(
                    ErrorLedger.user_id == current_user.id,
                    ErrorLedger.grammar_rule_tag == exercise.grammar_tag,
                    ErrorLedger.corrected_form == exercise.canonical_answer,
                    ErrorLedger.resolved.is_(False),
                )
            )
        ).scalar_one_or_none()

        raw_attempt = payload.user_answer.strip() or "<empty>"
        if existing_err is None:
            new_err = ErrorLedger(
                user_id=current_user.id,
                modality="writing",
                raw_input=raw_attempt,
                corrected_form=exercise.canonical_answer,
                grammar_rule_tag=exercise.grammar_tag,
                explanation_es=exercise.explanation_es,
                occurrences=1,
                resolved=False,
                last_seen_at=now,
            )
            db.add(new_err)
            error_occurrences = 1
        else:
            existing_err.occurrences += 1
            existing_err.raw_input = raw_attempt
            existing_err.last_seen_at = now
            error_occurrences = existing_err.occurrences

    await db.commit()
    await db.refresh(skill_vec)

    return SubmitItemResponse(
        is_correct=is_correct,
        item_id=exercise.item_id,
        exercise_type=exercise.exercise_type,
        canonical_answer=exercise.canonical_answer,
        explanation_es=exercise.explanation_es,
        target_lexeme=exercise.target_lexeme,
        grammar_tag=exercise.grammar_tag,
        verified_modality=verified_channel,
        srs_state=str(updated_card.state),
        stability=updated_card.stability,
        scheduled_days=updated_card.scheduled_days,
        passive_recognized=updated_card.passive_recognized,
        written_verified=updated_card.written_verified,
        spoken_verified=updated_card.spoken_verified,
        error_logged=error_logged,
        error_occurrences=error_occurrences,
        skill_vector=SkillVectorOut.model_validate(skill_vec),
    )


@practice_router.post(
    "/complete-session",
    response_model=CompleteSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def complete_practice_session(
    payload: CompleteSessionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompleteSessionResponse:
    """Persist completed session (including 1-minute clean exit) into `session_logs`."""
    now = datetime.now(UTC)
    started = now - timedelta(seconds=payload.duration_seconds)
    log_row = SessionLog(
        user_id=current_user.id,
        session_type=payload.session_type,
        duration_seconds=payload.duration_seconds,
        summary_payload={
            "items_completed": payload.items_completed,
            "correct_count": payload.correct_count,
            "node_slug": payload.node_slug,
        },
        started_at=started,
        completed_at=now,
    )
    db.add(log_row)
    await db.commit()
    await db.refresh(log_row)

    return CompleteSessionResponse(
        session_log_id=log_row.id,
        session_type=log_row.session_type,
        duration_seconds=log_row.duration_seconds,
        completed_at=now,
    )


@tts_router.get("/{sha256_hash}")
async def get_tts_audio(
    sha256_hash: str,
    cache_service: Annotated[TTSCacheService, Depends(get_tts_cache_service)],
    _rate_guard: Annotated[None, Depends(rate_limit_tts)],
    text: Annotated[str | None, Query(max_length=320)] = None,
) -> Response:
    """Serve or synthesize on-demand permanent SHA-256 cached TTS audio (`audio/wav`)."""
    normalized_hash = sha256_hash.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", normalized_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid SHA-256 audio hash format.",
        )

    known_text = get_tts_hash_lookup().get(normalized_hash)
    if known_text is None and text is not None:
        if TTSCacheService.hash_text(text) != normalized_hash:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provided text does not match the requested SHA-256 hash.",
            )
        known_text = text

    try:
        audio_bytes, cache_source = await cache_service.get_or_create_audio(
            sha256_hash=normalized_hash,
            tts_text=known_text,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unknown TTS SHA-256 hash.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloud TTS temporarily unavailable; use client speech synthesis.",
        ) from exc

    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-TTS-Cache": cache_source,
        },
    )
