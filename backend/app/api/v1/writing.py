"""Progressive & C1/C2 3-Layer Writing Studio Endpoints (`/api/v1/writing/*`)."""

from datetime import UTC, datetime
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.writing_coach import (
    WritingEvaluationSchema,
    evaluate_and_persist_writing,
)
from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import rate_limit_writing
from app.models.entities import CurriculumNode, SkillVector, SRSItem, User
from app.schemas.api import SkillVectorOut

router = APIRouter(prefix="/writing", tags=["writing"])


class EvaluateWritingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_text: str = Field(..., min_length=10, max_length=1000)
    original_text: str = Field(..., min_length=10, max_length=6000)
    node_slug: str | None = Field(default=None, max_length=120)


class EvaluateWritingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submission_id: UUID
    evaluation: WritingEvaluationSchema
    inserted_srs_keys: list[str]
    skill_vector: SkillVectorOut


class SavePhraseToSRSRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lexeme: str = Field(..., min_length=2, max_length=160)
    context_example_en: str = Field(..., min_length=5, max_length=320)
    meaning_es: str = Field(default="Expresión guardada desde Taller de Escritura", max_length=200)


class SavePhraseToSRSResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str
    already_existed: bool


@router.post(
    "/evaluate",
    response_model=EvaluateWritingResponse,
    dependencies=[Depends(rate_limit_writing)],
)
async def evaluate_writing_submission(
    payload: EvaluateWritingRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EvaluateWritingResponse:
    """Evaluate writing across 3 comparative layers (`direct_fix`, `native_rewrite`, `c1_upgrade`)."""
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

    node_uuid: UUID | None = None
    if payload.node_slug:
        node_row = (
            await db.execute(
                select(CurriculumNode).where(CurriculumNode.node_slug == payload.node_slug)
            )
        ).scalar_one_or_none()
        if node_row is not None:
            node_uuid = node_row.id

    submission, evaluation, inserted_keys = await evaluate_and_persist_writing(
        db,
        user_id=current_user.id,
        skill_vector=skill_vec,
        prompt_text=payload.prompt_text,
        original_text=payload.original_text,
        curriculum_node_id=node_uuid,
    )

    return EvaluateWritingResponse(
        submission_id=submission.id,
        evaluation=evaluation,
        inserted_srs_keys=inserted_keys,
        skill_vector=SkillVectorOut.model_validate(skill_vec),
    )


@router.post(
    "/save-phrase",
    response_model=SavePhraseToSRSResponse,
    status_code=status.HTTP_201_CREATED,
)
async def save_writing_phrase_to_srs(
    payload: SavePhraseToSRSRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SavePhraseToSRSResponse:
    """One-click save of a high-value phrase from Writing Studio directly into `srs_items`."""
    clean_slug = re.sub(r"[^a-z0-9]+", "_", payload.lexeme.strip().lower()).strip("_")[:90]
    item_key = f"saved_{clean_slug}"

    existing = (
        await db.execute(
            select(SRSItem).where(
                SRSItem.user_id == current_user.id,
                SRSItem.item_key == item_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return SavePhraseToSRSResponse(item_key=item_key, already_existed=True)

    now = datetime.now(UTC)
    db.add(
        SRSItem(
            user_id=current_user.id,
            item_key=item_key,
            item_data={
                "target_lexeme": payload.lexeme.strip(),
                "prompt_en": payload.context_example_en.strip(),
                "explanation_es": payload.meaning_es.strip(),
                "grammar_tag": "saved_writing_upgrade",
            },
            stability=3.0,
            difficulty=5.0,
            scheduled_days=3,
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
    await db.commit()
    return SavePhraseToSRSResponse(item_key=item_key, already_existed=False)
