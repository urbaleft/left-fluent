"""Elastic Session Planning endpoint: `POST /api/v1/sessions/plan`."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.entities import SkillVector, User
from app.schemas.api import SessionPlanRequest, SessionPlanResponse
from app.services.session_builder import build_elastic_session_plan

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("/plan", response_model=SessionPlanResponse)
async def plan_elastic_session(
    payload: SessionPlanRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SessionPlanResponse:
    """Build a 0-ms database-driven Elastic Session Plan respecting the 70/30 (i+1) rule."""
    skill_vector = current_user.skill_vector
    if skill_vector is None:
        skill_vector = SkillVector(
            user_id=current_user.id,
            listening=0,
            speaking=0,
            writing=0,
            grammar=0,
            lexical_range=0,
            cefr_level="A1",
            weekly_history=[],
        )
        db.add(skill_vector)
        await db.commit()
        await db.refresh(skill_vector)

    return await build_elastic_session_plan(
        db,
        user_id=current_user.id,
        skill_vector=skill_vector,
        target_minutes=payload.target_minutes,
    )
