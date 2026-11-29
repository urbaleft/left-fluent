"""Pytest async fixtures for LEFT Fluent Backend (Phase 1)."""

import os
from collections.abc import AsyncGenerator

# Configure required environment variables BEFORE importing app modules (zero real model literals)
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-secret-with-at-least-32-bytes-of-entropy-left-fluent")
os.environ.setdefault("GEMINI_API_KEY", "test-only-api-key-never-exposed")
os.environ.setdefault("GEMINI_LIVE_MODEL", "env-test-live-model")
os.environ.setdefault("GEMINI_FAST_MODEL", "env-test-fast-model")
os.environ.setdefault("GEMINI_PRO_MODEL", "env-test-pro-model")
os.environ.setdefault("GEMINI_TTS_MODEL", "env-test-tts-model")
os.environ.setdefault("GCS_TTS_BUCKET", "left-fluent-tts-cache")

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import get_db
from app.main import app
from app.models import Base


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a fresh isolated in-memory async database with all 7 nuclear tables."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def api_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an async HTTPX client wired to the FastAPI ASGI app."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    app.dependency_overrides.clear()
