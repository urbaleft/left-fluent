"""Strict Pydantic v2 contracts for Authentication, Dashboard, FSRS, and Elastic Sessions."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

CEFRLevel = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
SessionMode = Literal[
    "early_exit_1m",
    "express_5m",
    "standard_10m",
    "immersion_20m_plus",
]


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    database_connected: bool
    critical_env_ready: bool
    checks: dict[str, bool]


class AccessPolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_code_required: bool


class QuickAccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_code: str = Field(..., min_length=1, max_length=64)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=120)
    native_lang: str = Field(default="es", min_length=2, max_length=10)
    daily_goal_minutes: int = Field(default=10, ge=5, le=60)
    invite_code: str = Field(default="", max_length=64)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Display name must contain at least 2 non-space characters.")
        return cleaned


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    email: EmailStr
    display_name: str
    native_lang: str
    daily_goal_minutes: int
    created_at: datetime


class SkillVectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    listening: int = Field(..., ge=0, le=1000)
    speaking: int = Field(..., ge=0, le=1000)
    writing: int = Field(..., ge=0, le=1000)
    grammar: int = Field(..., ge=0, le=1000)
    lexical_range: int = Field(..., ge=0, le=1000)
    cefr_level: CEFRLevel
    weekly_history: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfileOut
    skill_vector: SkillVectorOut


class TripleMasterySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_items: int
    due_now_count: int
    fully_mastered_count: int
    pending_spoken_verification: int
    pending_written_verification: int


class DashboardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: UserProfileOut
    skill_vector: SkillVectorOut
    active_streak_days: int = Field(..., ge=0)
    pending_errors_count: int = Field(..., ge=0)
    needs_placement_test: bool
    triple_mastery: TripleMasterySummary


class SessionPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_minutes: int = Field(
        default=10,
        ge=1,
        le=90,
        description="Elastic duration in minutes: 1 (early exit), 5, 10, or 20+.",
    )


class PlannedItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str
    zone: Literal["consolidated", "friction_i_plus_1"]
    target_modality: Literal["passive", "written", "spoken"]
    prompt_en: str
    explanation_es: str
    cefr_level: CEFRLevel


class SessionBlockOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_order: int
    block_type: Literal[
        "error_rescue",
        "curriculum_input",
        "live_conversation",
        "focused_writing",
        "consolidation_sprint",
    ]
    title_es: str
    allocated_seconds: int
    target_skill: str
    items: list[PlannedItemOut]
    node_slug: str | None = None
    conversational_mode: Literal[
        "roleplay_3_missions", "shadow_fluency", "connector_shadowing"
    ] | None = None
    missions_es: list[str] = Field(default_factory=list)
    writing_prompt_en: str | None = None


class CognitiveMixOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consolidated_ratio: float
    friction_i_plus_1_ratio: float
    consolidated_items_count: int
    friction_items_count: int


class SessionPlanResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_mode: SessionMode
    requested_minutes: int
    total_allocated_seconds: int
    cefr_target: CEFRLevel
    weakest_skill_focus: str
    early_exit_1m_available: bool = True
    generated_in_zero_ms_mode: bool = True
    cognitive_mix: CognitiveMixOut
    blocks: list[SessionBlockOut]
