#!/usr/bin/env bash
set -euo pipefail

export PORT="${PORT:-10000}"
export DATABASE_URL="${DATABASE_URL:-AUTO_CLOUD_SQLITE}"
export ACCESS_INVITE_CODE="${ACCESS_INVITE_CODE:-LEFT2026}"
if [[ -z "${JWT_SECRET:-}" ]]; then
  export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
fi

echo "[LEFT Fluent Unified] Running database migrations (alembic upgrade head)..."
cd /app/backend
alembic upgrade head

echo "[LEFT Fluent Unified] Checking curriculum_nodes bootstrap state (36 A1-C2 nodes)..."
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
            print(f"[LEFT Fluent Unified] Auto-seeded {stats['total_nodes']} curriculum nodes ({stats['total_exercises']} exercises).")
        else:
            print(f"[LEFT Fluent Unified] curriculum_nodes already populated ({count} nodes). Skipping seed.")
    await engine.dispose()

asyncio.run(ensure_seeded())
PY

echo "[LEFT Fluent Unified] Starting FastAPI async engine on 127.0.0.1:8000..."
uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --ws-ping-interval 20 \
  --ws-ping-timeout 20 \
  --proxy-headers \
  --forwarded-allow-ips="*" &
BACKEND_PID=$!

echo "[LEFT Fluent Unified] Starting Next.js standalone PWA on 127.0.0.1:3000..."
cd /app/frontend
PORT=3000 HOSTNAME="127.0.0.1" BACKEND_INTERNAL_URL="http://127.0.0.1:8000" node server.js &
FRONTEND_PID=$!

# Wait up to 20s for internal upstream sockets before opening public NGINX listener
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1 && curl -fsS http://127.0.0.1:3000 >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

envsubst '${PORT}' < /app/docker/nginx.conf.template > /tmp/nginx.conf
echo "[LEFT Fluent Unified] Serving PWA + REST + Live WebSockets on 0.0.0.0:${PORT}"

nginx -e /dev/stderr -c /tmp/nginx.conf -g 'daemon off;' &
NGINX_PID=$!

cleanup() {
  kill -TERM "$NGINX_PID" "$FRONTEND_PID" "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup SIGINT SIGTERM

wait -n "$BACKEND_PID" "$FRONTEND_PID" "$NGINX_PID"
EXIT_CODE=$?
cleanup
exit "$EXIT_CODE"
