#!/usr/bin/env bash
set -euo pipefail

echo "[LEFT Fluent] Running database migrations (alembic upgrade head)..."
alembic upgrade head

echo "[LEFT Fluent] Checking curriculum_nodes bootstrap state..."
python - <<'PY'
import asyncio
import os
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.core.config import build_async_engine_connect_args, normalize_database_url
from app.models.entities import CurriculumNode
from scripts.load_curriculum import upsert_curriculum_nodes

async def ensure_seeded() -> None:
    db_url = normalize_database_url(os.environ["DATABASE_URL"])
    engine = create_async_engine(
        db_url,
        future=True,
        connect_args=build_async_engine_connect_args(db_url),
    )
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with factory() as session:
        count = int((await session.execute(select(func.count(CurriculumNode.id)))).scalar_one())
        if count == 0:
            stats = await upsert_curriculum_nodes(session)
            print(f"[LEFT Fluent] Auto-seeded {stats['total_nodes']} curriculum nodes ({stats['total_exercises']} exercises).")
        else:
            print(f"[LEFT Fluent] curriculum_nodes already populated ({count} nodes). Skipping seed.")
    await engine.dispose()

asyncio.run(ensure_seeded())
PY

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8080}" \
  --ws-ping-interval 20 \
  --ws-ping-timeout 20 \
  --proxy-headers \
  --forwarded-allow-ips="*"
