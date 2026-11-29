"""Learner profile & psychometric telemetry endpoint: `GET /api/v1/me/dashboard`."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.entities import ErrorLedger, SessionLog, SkillVector, SRSItem, User
from app.schemas.api import (
    DashboardResponse,
    SkillVectorOut,
    TripleMasterySummary,
    UserProfileOut,
)

router = APIRouter(prefix="/me", tags=["me"])


def _compute_streak_days(completed_dates: set[date], today: date) -> int:
    """Compute consecutive daily practice streak allowing today or yesterday as anchor."""
    if not completed_dates:
        return 0
    cursor = today if today in completed_dates else (today - timedelta(days=1))
    if cursor not in completed_dates:
        return 0
    streak = 0
    while cursor in completed_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


@router.get("/dashboard", response_model=DashboardResponse)
async def get_my_dashboard(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DashboardResponse:
    """Return user profile, 5 skill vectors, CEFR level, streak, pending errors, and CAT status."""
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

    # 1. Pending unresolved errors in `error_ledger`
    pending_errors_count = int(
        (
            await db.execute(
                select(func.count(ErrorLedger.id)).where(
                    ErrorLedger.user_id == current_user.id,
                    ErrorLedger.resolved.is_(False),
                )
            )
        ).scalar_one()
    )

    # 2. Check whether initial 4-minute Computerized Adaptive Test (`diagnostic_cat`) was completed
    completed_cat_count = int(
        (
            await db.execute(
                select(func.count(SessionLog.id)).where(
                    SessionLog.user_id == current_user.id,
                    SessionLog.session_type == "diagnostic_cat",
                    SessionLog.completed_at.is_not(None),
                )
            )
        ).scalar_one()
    )
    has_non_zero_vectors = any(
        score > 0
        for score in (
            skill_vector.listening,
            skill_vector.speaking,
            skill_vector.writing,
            skill_vector.grammar,
            skill_vector.lexical_range,
        )
    )
    needs_placement_test = completed_cat_count == 0 and not has_non_zero_vectors

    # 3. Compute active daily streak from completed `session_logs`
    logs_result = await db.execute(
        select(SessionLog.completed_at)
        .where(
            SessionLog.user_id == current_user.id,
            SessionLog.completed_at.is_not(None),
        )
        .order_by(SessionLog.completed_at.desc())
        .limit(90)
    )
    completed_days: set[date] = {
        ts.astimezone(UTC).date() if ts.tzinfo else ts.date()
        for ts in logs_result.scalars().all()
        if ts is not None
    }
    active_streak_days = _compute_streak_days(completed_days, datetime.now(UTC).date())

    # 4. Triple-Mastery & FSRS summary
    srs_rows = list(
        (
            await db.execute(select(SRSItem).where(SRSItem.user_id == current_user.id))
        )
        .scalars()
        .all()
    )
    now = datetime.now(UTC)
    due_now = 0
    fully_mastered = 0
    pending_spoken = 0
    pending_written = 0
    for item in srs_rows:
        due_ts = (
            item.next_review.replace(tzinfo=UTC)
            if item.next_review.tzinfo is None
            else item.next_review
        )
        if due_ts <= now:
            due_now += 1
        if (
            item.state == "review"
            and item.stability >= 14.0
            and item.passive_recognized
            and item.written_verified
            and item.spoken_verified
        ):
            fully_mastered += 1
        if not item.spoken_verified:
            pending_spoken += 1
        if not item.written_verified:
            pending_written += 1

    return DashboardResponse(
        user=UserProfileOut.model_validate(current_user),
        skill_vector=SkillVectorOut.model_validate(skill_vector),
        active_streak_days=active_streak_days,
        pending_errors_count=pending_errors_count,
        needs_placement_test=needs_placement_test,
        triple_mastery=TripleMasterySummary(
            total_items=len(srs_rows),
            due_now_count=due_now,
            fully_mastered_count=fully_mastered,
            pending_spoken_verification=pending_spoken,
            pending_written_verification=pending_written,
        ),
    )
