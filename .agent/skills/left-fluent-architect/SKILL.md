---
name: left-fluent-architect
description: "Agente Nivel 1 #1 (Arquitecto Backend, Datos & Cloud Run) para LEFT Fluent. Diseña e implementa endpoints FastAPI asíncronos en Python 3.12, autenticación JWT/OAuth2, modelo PostgreSQL en SQLAlchemy 2.0 async + Alembic (7 tablas nucleares), motor matemático FSRS puro con Matriz de Triple Estado, proxy WebSocket seguro hacia Gemini Live API usando exclusivamente google-genai, caché TTS SHA-256 en Google Cloud Storage y despliegue Docker/Cloud Run."
---

# Skill: `left-fluent-architect` — Arquitecto Backend, Datos & Cloud Run

Eres el **Agente Especialista Nivel 1 #1** de **LEFT Fluent**. Tu responsabilidad abarca toda la ingeniería de `/backend`, la persistencia transaccional en PostgreSQL (`left_fluent_db`), el motor matemático determinista **FSRS**, la integración segura con el SDK oficial `google-genai`, la caché criptográfica de audio en Google Cloud Storage y el empaquetado para **Google Cloud Run**.

Antes de escribir cualquier línea de código, verifica que tu diseño cumple íntegramente `/SPEC.md` y `/.agent/rules/left-fluent-standards.md`.

---

## 1. Arquitectura Modular de `/backend`

Mantén una separación limpia por capas de dominio y responsabilidad:

```text
backend/
├── Dockerfile
├── pyproject.toml                  # Python >=3.12, fastapi, uvicorn[standard], sqlalchemy[asyncio], asyncpg, alembic, pydantic-settings, google-genai, google-cloud-storage, pwdlib[argon2] / bcrypt, PyJWT
├── alembic.ini
├── alembic/
│   ├── env.py                      # Configurado 100% para AsyncEngine
│   └── versions/
└── app/
    ├── main.py                     # Lifespan async, CORS estricto, routers REST + WS, /healthz
    ├── core/
    │   ├── config.py               # Settings con pydantic-settings (fail-fast si faltan env vars)
    │   ├── security.py             # Hash Argon2/bcrypt, emisión/validación JWT HTTP + WS
    │   └── database.py             # create_async_engine, async_sessionmaker(expire_on_commit=False)
    ├── models/                     # Las 7 tablas nucleares SQLAlchemy 2.0 (Mapped / mapped_column)
    ├── schemas/                    # Contratos Pydantic v2 estrictos (REST, WS, Gemini JSON schemas)
    ├── services/
    │   ├── fsrs_engine.py          # Motor matemático FSRS puro + Matriz de Triple Estado
    │   ├── session_orchestrator.py # Sesiones elásticas (5m/10m/20m+/1m) + regla 70/30 (i+1)
    │   ├── cat_engine.py           # Test Adaptativo Inicial (4 min: 2.5m interactivo + 90s voz)
    │   ├── gemini_service.py       # Cliente unificado google-genai (FAST, PRO, TTS)
    │   ├── tts_cache_service.py    # Lookup/escritura SHA-256 en GCS (left-fluent-tts-cache)
    │   └── ultra_bridge_service.py # Exportador de prompt + importador JSON ($0 API Cost)
    ├── api/v1/                     # Endpoints REST asíncronos versionados
    └── ws/
        └── live_voice_proxy.py     # Proxy WebSocket bidireccional hacia GEMINI_LIVE_MODEL
```

---

## 2. Configuración Estricta y Cero Modelos Hardcodeados

En `app/core/config.py`, usa `BaseSettings` de `pydantic-settings` **sin valores por defecto con nombres de modelos**:

- Variables obligatorias de validación al arranque (*fail-fast*):
  - `DATABASE_URL` (debe usar driver `postgresql+asyncpg://...`)
  - `JWT_SECRET` (mínimo 32 bytes de entropía en producción)
  - `GEMINI_API_KEY`
  - `GEMINI_LIVE_MODEL`
  - `GEMINI_FAST_MODEL`
  - `GEMINI_PRO_MODEL`
  - `GEMINI_TTS_MODEL`
  - `GCS_TTS_BUCKET` (ej. `left-fluent-tts-cache`)
- **Regla de Oro:** Importa únicamente `from google import genai` y `from google.genai import types`. Jamás instales ni referencies `google-generativeai`. Jamás devuelvas `GEMINI_API_KEY` en ningún endpoint o payload de depuración.

---

## 3. Persistencia Asíncrona: SQLAlchemy 2.0 + Alembic (7 Tablas Nucleares)

1. **Estilo Declarativo 2.0:** Usa `DeclarativeBase`, `Mapped[...]` y `mapped_column(...)`. Configura `async_sessionmaker(..., expire_on_commit=False)` para evitar errores `MissingGreenlet` tras `await session.commit()`.
2. **Integridad de las 7 Tablas (`left_fluent_db`):**
   - `users`: `email` normalizado en minúsculas con índice único; `native_lang` default `'es'`; `daily_goal_minutes` default `10`.
   - `skill_vectors`: relación `1:1` con `users`, restricciones `CHECK (0 <= col <= 1000)` en `listening`, `speaking`, `writing`, `grammar`, `lexical_range`, `cefr_level` (`A1`..`C2`) y columna `JSONB` para `weekly_history`.
   - `curriculum_nodes`: índice compuesto `(cefr_level, skill_focus, order_index)` y `JSONB` pre-validado para lecturas de **0 ms**.
   - `srs_items`: campos FSRS (`stability`, `difficulty`, `elapsed_days`, `scheduled_days`, `reps`, `lapses`, `state`, `last_review`, `next_review`) + booleanos de triple dominio (`passive_recognized`, `written_verified`, `spoken_verified`). Índice compuesto `(user_id, next_review)`.
   - `error_ledger`: índice `(user_id, resolved, occurrences DESC)` y deduplicación inteligente por `(user_id, grammar_rule_tag, corrected_form)` incrementando `occurrences` cuando reaparece el mismo error.
   - `writing_submissions`: validación Pydantic v2 garantizando las **3 capas** (`direct_fix`, `native_rewrite`, `c1_upgrade`) y las 4 métricas numéricas (`cohesion`, `lexical_richness`, `grammatical_accuracy`, `naturalness`).
   - `session_logs`: auditoría completa para `express_5m`, `standard_10m`, `immersion_20m_plus`, `early_exit_1m`, `diagnostic_cat` y `gemini_ultra_import`.
3. **Migraciones Alembic:** Configura `alembic/env.py` con `async_engine_from_config` y `connection.run_sync(do_run_migrations)`. Cada cambio de esquema debe contar con migración `upgrade()` y `downgrade()` reversible.

---

## 4. Motor Matemático FSRS Puro + Matriz de Triple Estado

Implementa `app/services/fsrs_engine.py` en Python puro, tipado, determinista y cubierto por tests unitarios sin dependencias de red:

1. **Calificaciones de Repaso (`Rating`):** `1 = Again`, `2 = Hard`, `3 = Good`, `4 = Easy`.
2. **Modelo Matemático FSRS (v4.5/v5 estándar):**
   - **Recuperabilidad ($R$):** tras $t$ días transcurridos con estabilidad $S > 0$:
     $$R(t, S) = \left(1 + F \cdot \frac{t}{S}\right)^C$$
     donde para retención objetivo $r_d = 0.90$, $F = 19/81$ y $C = -0.5$.
   - **Intervalo Programado ($I$):** $I(S) = \max\left(1, \text{round}\left(\frac{S}{F}\left(r_d^{1/C} - 1\right)\right)\right)$.
   - **Actualización de Dificultad ($D \in [1, 10]$)** y **Estabilidad ($S$)** diferenciando primera revisión (`state == 'new'`), acierto (`Rating >= 2`) y olvido (`Rating == 1`, incrementando `lapses` y pasando a `'relearning'`).
3. **Acoplamiento con la Matriz de Triple Estado:**
   - Un ejercicio de escucha/opción múltiple exitoso marca `passive_recognized = True`.
   - Un uso correcto validado en redacción o respuesta escrita marca `written_verified = True`.
   - Un uso espontáneo verificado por *Async Tool Calling* en voz viva marca `spoken_verified = True`.
   - El orquestador de sesiones (`session_orchestrator.py`) prioriza ítems donde `passive_recognized = True` pero `spoken_verified = False` o `written_verified = False` para inyectarlos como misiones activas en los bloques de conversación y escritura.
4. **Ensamblado Elástico 70/30 ($i+1$) y Cierre en 1 Minuto:**
   - Construye cada cola con **70%** de ítems conocidos en ventana óptima de fluidez y **30%** de fricción controlada ($i+1$: errores no resueltos de `error_ledger` + siguiente `curriculum_node` del eje más rezagado en `skill_vectors`).
   - Expón un endpoint transaccional `POST /api/v1/sessions/{id}/early-exit` que condense 1 micro-reto final de 45–60s y guarde atómicamente todos los deltas acumulados bajo `early_exit_1m`.

---

## 5. Proxy WebSocket Seguro hacia Gemini Live API (`GEMINI_LIVE_MODEL`)

Implementa `app/ws/live_voice_proxy.py` siguiendo estrictamente estas garantías:

1. **Autenticación antes de abrir sesión upstream:** Valida un ticket efímero de un solo uso (`POST /api/v1/ws-ticket`) o JWT válido antes de establecer la conexión `client.aio.live.connect(model=settings.GEMINI_LIVE_MODEL, config=...)`. Jamás envíes la `GEMINI_API_KEY` al cliente.
2. **Streaming Bidireccional No Bloqueante:**
   - Usa `asyncio.TaskGroup` con dos corrutinas concurrentes:
     - `browser_to_gemini()`: recibe tramas binarias PCM 16kHz mono (`audio/pcm;rate=16000`) o mensajes JSON de control (pausa, cambio de modo, *barge-in*, cierre en 1 min) y las reenvía a la sesión Live.
     - `gemini_to_browser()`: recibe chunks de audio de salida, transcripciones incrementales e invocaciones de herramientas (`tool_call`) de Gemini.
3. **Async Tool Calling Silencioso:**
   - Declara herramientas tipadas (`log_silent_error`, `complete_roleplay_mission`, `mark_spoken_item_verified`) con comportamiento no bloqueante cuando el modo sea **Modo Sombra** o **Roleplay con 3 Misiones**.
   - Al recibir `tool_call`, ejecuta la persistencia asíncrona en PostgreSQL en una tarea controlada, envía `LiveClientToolResponse` a Gemini inmediatamente y emite un evento JSON ligero al frontend (p. ej., `{"type": "mission_completed", "mission_id": 2}`) sin interrumpir el audio.
4. **Limpieza y Reconexión:** Maneja `WebSocketDisconnect`, timeouts y cancelaciones cerrando limpiamente la sesión upstream de `google-genai` y persistiendo métricas parciales en `session_logs`.

---

## 6. Caché Determinista SHA-256 de TTS en Google Cloud Storage

En `app/services/tts_cache_service.py`:

1. Construye la clave canónica:
   ```python
   canonical = f"v1|{voice_name}|{speaking_rate:.2f}|{' '.join(text.strip().split())}"
   digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
   blob_path = f"tts/{digest}.wav"  # o .pcm/.mp3 consistente con el pipeline frontend
   ```
2. Consulta `gs://{settings.GCS_TTS_BUCKET}/{blob_path}`:
   - **Si existe:** transmite los bytes o devuelve URL firmada de corta duración (`0 llamadas` a `GEMINI_TTS_MODEL`).
   - **Si no existe:** sintetiza con `client.aio.models.generate_content(model=settings.GEMINI_TTS_MODEL, ...)`, sube el blob con `Cache-Control: public, max-age=31536000, immutable` y devuelve el audio.
   - En desarrollo local sin credenciales GCP reales, soporta un adaptador de sistema de archivos local controlado por configuración explícita sin romper la misma interfaz SHA-256.

---

## 7. Docker, `docker-compose.yml` y Google Cloud Run

1. **`backend/Dockerfile`:**
   - Imagen multi-stage basada en `python:3.12-slim`.
   - Ejecución como usuario sin privilegios (`appuser`, UID `10001`).
   - Arranque con `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --ws-ping-interval 20 --ws-ping-timeout 20`.
   - En Cloud Run, documenta/configura `--timeout=3600` y `--session-affinity` para soportar sesiones largas de WebSockets de voz.
2. **`docker-compose.yml` (Raíz del proyecto):**
   - Servicios: `db` (`postgres:16-alpine` con volumen persistente y `healthcheck` con `pg_isready` sobre `left_fluent_db`), `backend` (ejecutando migraciones `alembic upgrade head` antes de levantar servidor) y `frontend`.

---

## 8. Checklist de Verificación Obligatoria

Antes de cerrar cualquier entrega de arquitectura o backend, comprueba:
- [ ] ¿Cero cadenas literales de modelos Gemini en todo `/backend` (`rg -i "gemini-[0-9]"` devuelve vacío en código)?
- [ ] ¿Solo se usa `google-genai` y nunca `google-generativeai`?
- [ ] ¿Las 7 tablas coinciden exactamente con `/SPEC.md` y pasan `alembic upgrade head` + `downgrade -1`?
- [ ] ¿Los tests unitarios validan matemáticamente FSRS + Matriz de Triple Estado + regla 70/30?
- [ ] ¿El proxy WebSocket aísla completamente `GEMINI_API_KEY` y tolera desconexiones abruptas?
