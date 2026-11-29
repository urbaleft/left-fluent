# ==============================================================================
# LEFT Fluent v1.0 — Unified All-in-One Cloud Container (Render Free / Railway / Cloud Run)
# Serves Next.js Adaptive PWA + FastAPI Async + Live WebSockets on a single $PORT (<200MB RAM)
# ==============================================================================

# Stage 1: Build Next.js Standalone PWA (/frontend)
FROM node:22-bookworm-slim AS frontend-builder
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
ENV NEXT_PUBLIC_API_URL="" \
    NEXT_PUBLIC_WS_URL="" \
    NEXT_TELEMETRY_DISABLED=1
COPY frontend/ ./
RUN npm run build

# Stage 2: Build Python 3.12 Async Backend Virtualenv (/backend)
FROM python:3.12-slim-bookworm AS backend-builder
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --upgrade pip && \
    /opt/venv/bin/pip install -r requirements.txt

# Stage 3: Lightweight Non-Root Runtime (Python 3.12 + Node 22 + NGINX)
FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=10000

RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx-light \
    gettext-base \
    curl \
    libstdc++6 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /var/log/nginx /var/lib/nginx \
    && chown -R appuser:appuser /var/log/nginx /var/lib/nginx

COPY --from=frontend-builder /usr/local/bin/node /usr/local/bin/node
COPY --from=backend-builder /opt/venv /opt/venv

WORKDIR /app

# Backend pure Python layer
COPY --chown=appuser:appuser backend/alembic.ini ./backend/alembic.ini
COPY --chown=appuser:appuser backend/alembic ./backend/alembic
COPY --chown=appuser:appuser backend/curriculum_data ./backend/curriculum_data
COPY --chown=appuser:appuser backend/scripts ./backend/scripts
COPY --chown=appuser:appuser backend/app ./backend/app
COPY --chown=appuser:appuser backend/entrypoint.sh ./backend/entrypoint.sh

# Frontend pure Next.js standalone layer
COPY --from=frontend-builder --chown=appuser:appuser /frontend/public ./frontend/public
COPY --from=frontend-builder --chown=appuser:appuser /frontend/.next/standalone ./frontend/
COPY --from=frontend-builder --chown=appuser:appuser /frontend/.next/static ./frontend/.next/static

# Unified non-root reverse proxy & process supervisor
COPY --chown=appuser:appuser docker/nginx.conf.template ./docker/nginx.conf.template
COPY --chown=appuser:appuser docker/start-unified.sh ./docker/start-unified.sh

RUN chmod +x /app/docker/start-unified.sh /app/backend/entrypoint.sh && \
    node --version && python --version && nginx -v

USER appuser

EXPOSE 10000

ENTRYPOINT ["/app/docker/start-unified.sh"]
