"""Gemini Ultra Bridge Endpoints (`GET /export-prompt` & `POST /import-report` — $0 API Cost)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.session_auditor import (
    UltraBridgeReportSchema,
    build_ultra_bridge_export_prompt,
    import_ultra_bridge_report,
)
from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.entities import SkillVector, User
from app.schemas.api import CEFRLevel, SkillVectorOut

router = APIRouter(prefix="/ultra-bridge", tags=["ultra-bridge"])


class ExportPromptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cefr_level: CEFRLevel
    target_lexemes: list[str]
    watched_errors_count: int
    mega_prompt: str


class ImportReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_report: str = Field(..., min_length=5, max_length=16000)


class ImportReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_log_id: UUID
    report: UltraBridgeReportSchema
    verified_items_count: int
    resolved_errors_count: int
    before_vector: dict[str, Any]
    after_vector: SkillVectorOut


@router.get("/export-prompt", response_model=ExportPromptResponse)
async def export_ultra_prompt(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ExportPromptResponse:
    """Generate 1-click contextualized Mega-Prompt for 30-60m sessions in Gemini Ultra."""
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
        await db.commit()
        await db.refresh(skill_vec)

    result = await build_ultra_bridge_export_prompt(
        db,
        user_id=current_user.id,
        display_name=current_user.display_name,
        skill_vector=skill_vec,
    )
    return ExportPromptResponse.model_validate(result)


@router.post("/import-report", response_model=ImportReportResponse)
async def import_ultra_report(
    payload: ImportReportRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ImportReportResponse:
    """Import pasted Gemini Ultra JSON (or free-form summary) and sync all 7 tables."""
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

    outcome = await import_ultra_bridge_report(
        db,
        user_id=current_user.id,
        skill_vector=skill_vec,
        raw_report=payload.raw_report,
    )
    return ImportReportResponse(
        session_log_id=outcome["session_log_id"],  # type: ignore[arg-type]
        report=outcome["report"],  # type: ignore[arg-type]
        verified_items_count=int(outcome["verified_items_count"]),  # type: ignore[arg-type]
        resolved_errors_count=int(outcome["resolved_errors_count"]),  # type: ignore[arg-type]
        before_vector=dict(outcome["before_vector"]),  # type: ignore[arg-type]
        after_vector=SkillVectorOut.model_validate(outcome["after_vector"]),
    )
