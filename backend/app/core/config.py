"""Strict environment configuration for LEFT Fluent (Zero hardcoded AI models)."""

from functools import lru_cache
import json
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings injected strictly via environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Operational & CORS security metadata
    APP_NAME: str = "LEFT Fluent API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )
    # Dynamic production origin list (comma-separated or JSON array, e.g. Cloud Run frontend URL)
    ALLOWED_ORIGINS: str = ""

    # API Budget & Orphan Live Session Guards
    MAX_LIVE_MINUTES_PER_SESSION: int = Field(default=15, ge=1, le=60)
    LIVE_SILENCE_TIMEOUT_SECONDS: int = Field(default=90, ge=10, le=300)
    WS_HEARTBEAT_INTERVAL_SECONDS: int = Field(default=20, ge=5, le=60)

    # Rate limits (requests per 60-second sliding window)
    RATE_LIMIT_AUTH_PER_MIN: int = Field(default=20, ge=1, le=300)
    RATE_LIMIT_WRITING_PER_MIN: int = Field(default=12, ge=1, le=120)
    RATE_LIMIT_TTS_PER_MIN: int = Field(default=60, ge=1, le=600)

    # 1. PostgreSQL Async Database
    DATABASE_URL: str = Field(..., min_length=10)

    # 2. JWT & Auth Security
    JWT_SECRET: str = Field(..., min_length=16)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # 3. Exclusive google-genai SDK configuration (NEVER hardcode model names)
    GEMINI_API_KEY: str = Field(..., min_length=8)
    GEMINI_LIVE_MODEL: str = Field(..., min_length=3)
    GEMINI_FAST_MODEL: str = Field(..., min_length=3)
    GEMINI_PRO_MODEL: str = Field(..., min_length=3)
    GEMINI_TTS_MODEL: str = Field(..., min_length=3)

    # 4. Google Cloud Storage SHA-256 TTS Cache
    GCS_TTS_BUCKET: str = Field(default="left-fluent-tts-cache", min_length=3)

    @field_validator(
        "DATABASE_URL",
        "JWT_SECRET",
        "GEMINI_API_KEY",
        "GEMINI_LIVE_MODEL",
        "GEMINI_FAST_MODEL",
        "GEMINI_PRO_MODEL",
        "GEMINI_TTS_MODEL",
        "GCS_TTS_BUCKET",
    )
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Environment variable must not be empty or whitespace.")
        return cleaned

    @property
    def effective_allowed_origins(self) -> list[str]:
        """Resolve strict HTTPS/WSS CORS origins from `ALLOWED_ORIGINS` (or dev `CORS_ORIGINS`)."""
        raw = self.ALLOWED_ORIGINS.strip()
        if not raw:
            return list(self.CORS_ORIGINS)
        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    origins = [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
                    if origins:
                        return origins
            except Exception:
                pass
        origins = [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]
        return origins or list(self.CORS_ORIGINS)

    def verify_critical_vars(self) -> dict[str, bool]:
        """Return safe boolean readiness flags without exposing secret values."""
        placeholder_prefix = "<SET_"
        return {
            "database_url_configured": bool(self.DATABASE_URL),
            "jwt_secret_configured": bool(self.JWT_SECRET) and len(self.JWT_SECRET) >= 16,
            "gemini_api_key_configured": bool(self.GEMINI_API_KEY),
            "gemini_live_model_configured": not self.GEMINI_LIVE_MODEL.startswith(placeholder_prefix),
            "gemini_fast_model_configured": not self.GEMINI_FAST_MODEL.startswith(placeholder_prefix),
            "gemini_pro_model_configured": not self.GEMINI_PRO_MODEL.startswith(placeholder_prefix),
            "gemini_tts_model_configured": not self.GEMINI_TTS_MODEL.startswith(placeholder_prefix),
            "gcs_tts_bucket_configured": bool(self.GCS_TTS_BUCKET),
        }


@lru_cache
def get_settings() -> Settings:
    """Return cached validated Settings singleton (fail-fast on missing env vars)."""
    return Settings()
