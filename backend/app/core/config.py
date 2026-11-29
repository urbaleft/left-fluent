"""Strict environment configuration for LEFT Fluent (Zero hardcoded AI models)."""

from functools import lru_cache
import json
import os
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LIBPQ_UNSUPPORTED_PARAMS = frozenset(
    {"channel_binding", "gssencmode", "target_session_attrs", "krbsrvname"}
)


def normalize_database_url(raw_value: str) -> str:
    """Normalize raw Postgres/Neon URLs (or `psql '...'` snippets) for SQLAlchemy `asyncpg`."""
    cleaned = raw_value.strip()
    if cleaned.startswith("DATABASE_URL="):
        cleaned = cleaned[len("DATABASE_URL=") :].strip()
    if cleaned.lower().startswith("psql "):
        cleaned = cleaned[5:].strip()
    if (cleaned.startswith("'") and cleaned.endswith("'")) or (
        cleaned.startswith('"') and cleaned.endswith('"')
    ):
        cleaned = cleaned[1:-1].strip()

    upper = cleaned.upper()
    if upper in ("AUTO", "AUTO_SQLITE", "AUTO_CLOUD_SQLITE") or upper.startswith("PEGA_AQUI"):
        return "sqlite+aiosqlite:////tmp/left_fluent.db"

    if not cleaned or cleaned.startswith("sqlite"):
        return cleaned

    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+asyncpg://" + cleaned[len("postgresql://") :]
    elif cleaned.startswith("postgresql+psycopg://") or cleaned.startswith("postgresql+psycopg2://"):
        cleaned = "postgresql+asyncpg://" + cleaned.split("://", 1)[1]

    if not cleaned.startswith("postgresql+asyncpg://"):
        return cleaned

    parsed = urlsplit(cleaned)
    raw_params = parse_qsl(parsed.query, keep_blank_values=True)
    normalized_params: list[tuple[str, str]] = []
    has_ssl = any(k == "ssl" for k, _ in raw_params)
    has_stmt_cache = any(k == "prepared_statement_cache_size" for k, _ in raw_params)

    for key, val in raw_params:
        if key in _LIBPQ_UNSUPPORTED_PARAMS:
            continue
        if key == "sslmode":
            if not has_ssl and val in ("require", "verify-ca", "verify-full", "prefer"):
                normalized_params.append(("ssl", "require"))
                has_ssl = True
            continue
        normalized_params.append((key, val))

    if parsed.hostname and "-pooler" in parsed.hostname and not has_stmt_cache:
        normalized_params.append(("prepared_statement_cache_size", "0"))

    new_query = urlencode(normalized_params)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


def build_async_engine_connect_args(database_url: str) -> dict[str, object]:
    """Return `connect_args` safe for PgBouncer/Neon transaction poolers (`-pooler`)."""
    if database_url.startswith("postgresql+asyncpg://") and "-pooler" in database_url:
        return {"statement_cache_size": 0}
    return {}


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
    # Dynamic production origin list (comma-separated or JSON array, e.g. Cloud Run / Render URL)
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
    ACCESS_INVITE_CODE: str = ""

    # 3. Exclusive google-genai SDK configuration (NEVER hardcode model names)
    GEMINI_API_KEY: str = Field(..., min_length=8)
    GEMINI_LIVE_MODEL: str = Field(..., min_length=3)
    GEMINI_FAST_MODEL: str = Field(..., min_length=3)
    GEMINI_PRO_MODEL: str = Field(..., min_length=3)
    GEMINI_TTS_MODEL: str = Field(..., min_length=3)

    # 4. Google Cloud Storage SHA-256 TTS Cache
    GCS_TTS_BUCKET: str = Field(default="left-fluent-tts-cache", min_length=3)

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_db_url(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_database_url(value)
        return value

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
        """Resolve strict HTTPS/WSS CORS origins from `ALLOWED_ORIGINS` (plus `RENDER_EXTERNAL_URL`)."""
        raw = self.ALLOWED_ORIGINS.strip()
        origins: list[str] = []
        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    origins = [str(item).strip().rstrip("/") for item in parsed if str(item).strip()]
            except Exception:
                origins = []
        elif raw:
            origins = [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]

        if not origins:
            origins = list(self.CORS_ORIGINS)

        render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url and render_url not in origins:
            origins.append(render_url)

        return origins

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
