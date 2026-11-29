"""LEFT Fluent v1.0 — FastAPI Async Cloud Run Entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import auth, cat, live, me, sessions, ultra_bridge, writing
from app.api.v1.practice import practice_router, tts_router
from app.core.config import Settings, get_settings
from app.core.database import dispose_engine, get_db
from app.schemas.api import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Validate mandatory environment configuration at startup and dispose pools on exit."""
    get_settings()
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "LEFT Fluent v1.0 — Adaptive Cloud English Mastery API "
            "(CEFR A1-C2, Pure FSRS + Triple Mastery, Elastic 70/30 Sessions)."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.effective_allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    @application.get("/healthz", response_model=HealthResponse, include_in_schema=False)
    async def health_check(
        db: Annotated[AsyncSession, Depends(get_db)],
        cfg: Annotated[Settings, Depends(get_settings)],
    ) -> HealthResponse:
        """Verify service liveness, critical environment variables, and async DB readiness."""
        db_ok = False
        try:
            await db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        checks = cfg.verify_critical_vars()
        critical_ready = all(checks.values())
        overall_status = "ok" if (db_ok and critical_ready) else "degraded"

        return HealthResponse(
            status=overall_status,
            service=cfg.APP_NAME,
            version=cfg.APP_VERSION,
            environment=cfg.ENVIRONMENT,
            database_connected=db_ok,
            critical_env_ready=critical_ready,
            checks=checks,
        )

    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(me.router, prefix="/api/v1")
    application.include_router(sessions.router, prefix="/api/v1")
    application.include_router(practice_router, prefix="/api/v1")
    application.include_router(tts_router, prefix="/api/v1")
    application.include_router(cat.router, prefix="/api/v1")
    application.include_router(live.router, prefix="/api/v1")
    application.include_router(writing.router, prefix="/api/v1")
    application.include_router(ultra_bridge.router, prefix="/api/v1")

    return application


app = create_app()
