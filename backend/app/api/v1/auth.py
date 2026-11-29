"""Authentication endpoints: `/api/v1/auth/register` and `/api/v1/auth/login`."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import SkillVector, User
from app.schemas.api import (
    AccessPolicyResponse,
    AuthTokenResponse,
    LoginRequest,
    QuickAccessRequest,
    RegisterRequest,
    SkillVectorOut,
    UserProfileOut,
)

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    dependencies=[Depends(rate_limit_auth)],
)


@router.get("/access-policy", response_model=AccessPolicyResponse)
async def get_access_policy(
    cfg: Annotated[Settings, Depends(get_settings)],
) -> AccessPolicyResponse:
    """Return whether private invitation code is required to register new accounts."""
    return AccessPolicyResponse(
        invite_code_required=bool(cfg.ACCESS_INVITE_CODE.strip()),
    )


@router.post("/quick-access", response_model=AuthTokenResponse)
async def quick_access_login(
    payload: QuickAccessRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    cfg: Annotated[Settings, Depends(get_settings)],
) -> AuthTokenResponse:
    """1-step private PIN/password entry that logs into (or initializes) the owner account."""
    expected_code = cfg.ACCESS_INVITE_CODE.strip() or "LEFT2026"
    if not hmac.compare_digest(payload.access_code.strip(), expected_code):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Clave incorrecta. Inténtalo de nuevo.",
        )

    owner_email = "propietario@leftfluent.app"
    stmt = (
        select(User)
        .options(selectinload(User.skill_vector))
        .where(User.email == owner_email)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        user = User(
            email=owner_email,
            password_hash=hash_password(expected_code + "_owner_key"),
            display_name="Mi Cuenta",
            native_lang="es",
            daily_goal_minutes=10,
        )
        db.add(user)
        await db.flush()
        skill_vector = SkillVector(
            user_id=user.id,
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
        await db.refresh(user)
        await db.refresh(skill_vector)
    else:
        skill_vector = user.skill_vector
        if skill_vector is None:
            skill_vector = SkillVector(
                user_id=user.id,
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

    access_token = create_access_token(user.id, extra_claims={"email": user.email})
    return AuthTokenResponse(
        access_token=access_token,
        user=UserProfileOut.model_validate(user),
        skill_vector=SkillVectorOut.model_validate(skill_vector),
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_user(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    cfg: Annotated[Settings, Depends(get_settings)],
) -> AuthTokenResponse:
    """Create a new user account and atomically initialize their 5-axis `skill_vectors` row."""
    required_code = cfg.ACCESS_INVITE_CODE.strip()
    if required_code and not hmac.compare_digest(
        payload.invite_code.strip(), required_code
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Código de acceso privado incorrecto.",
        )

    normalized_email = payload.email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con este correo.",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        native_lang=payload.native_lang.strip().lower(),
        daily_goal_minutes=payload.daily_goal_minutes,
    )
    db.add(user)
    await db.flush()

    skill_vector = SkillVector(
        user_id=user.id,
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
    await db.refresh(user)
    await db.refresh(skill_vector)

    access_token = create_access_token(user.id, extra_claims={"email": user.email})
    return AuthTokenResponse(
        access_token=access_token,
        user=UserProfileOut.model_validate(user),
        skill_vector=SkillVectorOut.model_validate(skill_vector),
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login_user(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthTokenResponse:
    """Authenticate an existing user with email/password and return a signed JWT."""
    normalized_email = payload.email.strip().lower()
    stmt = (
        select(User)
        .options(selectinload(User.skill_vector))
        .where(User.email == normalized_email)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    skill_vector = user.skill_vector
    if skill_vector is None:
        skill_vector = SkillVector(
            user_id=user.id,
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

    access_token = create_access_token(user.id, extra_claims={"email": user.email})
    return AuthTokenResponse(
        access_token=access_token,
        user=UserProfileOut.model_validate(user),
        skill_vector=SkillVectorOut.model_validate(skill_vector),
    )
