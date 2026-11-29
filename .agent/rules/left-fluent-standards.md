# Reglas Globales de Ingeniería — Proyecto LEFT Fluent

Estas directivas son de **cumplimiento obligatorio e innegociable** para cualquier agente principal o subagente que diseñe, escriba, modifique, revise o despliegue artefactos en el workspace de **LEFT Fluent**.

---

## 1. `SPEC.md` como Fuente Única de Verdad Arquitectónica (SSOT)

1. Antes de proponer migraciones, endpoints, esquemas JSON, flujos de audio o componentes de UI, todo agente **debe consultar y respetar `/SPEC.md`**.
2. Las **7 tablas nucleares** de `left_fluent_db` (`users`, `skill_vectors`, `curriculum_nodes`, `srs_items`, `error_ledger`, `writing_submissions`, `session_logs`), el motor **FSRS con Matriz de Triple Estado de Dominio**, la regla de sesión elástica **70% consolidado / 30% fricción ($i+1$)**, el **cierre limpio en 1 minuto**, los **3 modos conversacionales** y el **Puente Gemini Ultra (\$0 API Cost)** no pueden simplificarse, omitirse ni reemplazarse por aproximaciones ad-hoc.
3. Si en una fase futura surge la necesidad justificada de ampliar el alcance arquitectónico, primero debe proponerse y aprobarse la actualización en `SPEC.md` antes de escribir código divergente.

---

## 2. Gobernanza Estricta de IA (`google-genai` Exclusivo y Cero Modelos en Código Duro)

1. **SDK Exclusivo:** En `/backend` solo está permitido el SDK oficial unificado **`google-genai`** (`from google import genai` / `from google.genai import types`).
   - Queda **TERMINANTEMENTE PROHIBIDO** instalar, importar o generar código legado con `google-generativeai` (deprecado), `vertexai.preview` heredado o wrappers no oficiales.
2. **Prohibición Total de Hardcoding de Modelos:** Ningún archivo `.py`, `.ts`, `.tsx`, test o script de producción puede contener cadenas literales con nombres de modelos Gemini como valores por defecto o constantes fijas.
3. **Inyección Exclusiva por Variables de Entorno:** Todos los modelos deben cargarse a través de configuración tipada (`pydantic-settings`) desde el entorno y fallar en el arranque (*fail-fast*) si no están definidos:
   - `GEMINI_LIVE_MODEL` — Sesiones WebSocket de voz bidireccional + *Async Tool Calling*.
   - `GEMINI_FAST_MODEL` — Micro-evaluaciones rápidas, Test Adaptativo Inicial (CAT) y armado de colas.
   - `GEMINI_PRO_MODEL` — Evaluación profunda de escritura avanzada (B2/C1/C2) en 3 capas.
   - `GEMINI_TTS_MODEL` — Síntesis neuronal de voz (invocada únicamente en *cache-miss* tras verificar SHA-256 en Google Cloud Storage `GCS_TTS_BUCKET`).
4. **Aislamiento de Credenciales:** `GEMINI_API_KEY` reside exclusivamente en el backend (variables de entorno de Cloud Run / Secret Manager). Jamás debe exponerse en variables `NEXT_PUBLIC_*`, respuestas HTTP, URLs ni código cliente.

---

## 3. Compatibilidad Total con Safari iOS (PWA Standalone) y Resiliencia Móvil

Cualquier funcionalidad de interfaz, audio o red en `/frontend` debe funcionar sin degradación en **iPhone ejecutando Safari iOS en modo PWA instalada (`display: "standalone"`)**, además de Android Tablet y PC Desktop:

1. **Desbloqueo Explícito de `AudioContext`:** Safari iOS suspende todo `AudioContext` creado fuera de una interacción directa del usuario. El motor de audio debe invocar `await audioContext.resume()` sincrónicamente dentro del manejador de evento táctil/click (`pointerdown` / `click`) que inicia la sesión o activa el micrófono, verificando `audioContext.state === "running"` antes de iniciar captura o reproducción.
2. **Multimedia y Pantalla:**
   - Todo elemento multimedia eventual debe incluir `playsInline` (`playsinline`) para impedir capturas a pantalla completa nativas de iOS.
   - Gestionar `navigator.wakeLock.request("screen")` con degradación elegante (*graceful fallback*) durante conversaciones de voz manos libres para evitar que el bloqueo de pantalla corte el micrófono.
3. **Safe Areas y Viewport Standalone:**
   - Configurar `viewportFit: "cover"` y aplicar `env(safe-area-inset-top)`, `env(safe-area-inset-bottom)`, `env(safe-area-inset-left)` y `env(safe-area-inset-right)` en cabeceras, barras inferiores de controles del pulgar y modales.
   - Usar unidades dinámicas de viewport (`100dvh`) en lugar de `100vh` estático para evitar recortes con barras del sistema en iOS/Android.
4. **Reconexión Limpia de WebSockets:**
   - Escuchar activamente `visibilitychange`, `pageshow`, `online` y cierres abruptos del socket al alternar entre Wi-Fi y datos móviles o al desbloquear pantalla.
   - Implementar reconexión con *exponential backoff* acotado + re-sincronización idempotente del estado de sesión en `/backend`, asegurando cero pérdida de progreso y limpieza ordenada de nodos `AudioWorklet` / pistas `MediaStreamTrack` previas antes de reabrir audio.

---

## 4. Separación Estricta `/backend` y `/frontend` con Tipado Riguroso

1. **Fronteras Desacopladas:**
   - `/backend` contiene exclusivamente el servidor Python 3.12 (FastAPI, SQLAlchemy 2.0 async, Alembic, motor FSRS, clientes `google-genai` y Google Cloud Storage).
   - `/frontend` contiene exclusivamente la aplicación Next.js (App Router), UI Tailwind CSS, `manifest.json`, Service Worker y módulos Web Audio API (`AudioWorklet`).
   - Prohibido mezclar lógica de acceso directo a base de datos o llamadas directas a Gemini en Route Handlers de Next.js; toda operación de negocio e IA pasa por `/backend`.
2. **Tipado Estricto en Python (`/backend`):**
   - **Pydantic v2** obligatorio (`ConfigDict(extra="forbid", from_attributes=True)` en payloads críticos) para todo request, response, payload JSONB (`curriculum_nodes`, `writing_submissions`, `ultra_bridge`) y `response_schema` enviado a Gemini.
   - **SQLAlchemy 2.0** moderno con anotaciones `Mapped[...]` y `mapped_column(...)` sobre `AsyncSession`. Prohibido el estilo legado `session.query(...)` síncrono.
   - Anotaciones de tipos completas en firmas de funciones y servicios.
3. **Tipado Estricto en TypeScript (`/frontend`):**
   - `tsconfig.json` con `"strict": true`, `"noImplicitAny": true`, `"strictNullChecks": true` y `"noUncheckedIndexedAccess": true`.
   - Prohibido el uso de `any` o `@ts-ignore` para silenciar errores de contrato entre frontend y backend.

---

## 5. Eficiencia Cloud, Costo Controlado y Calidad Pedagógica

1. **Carga Curricular en 0 ms:** El contenido estructurado de aprendizaje se sirve desde `curriculum_nodes` pre-validados; nunca se improvisa el currículo base gastando tokens de LLM en cada clic del alumno.
2. **Caché TTS Obligatoria:** Ninguna llamada a `GEMINI_TTS_MODEL` puede ejecutarse sin comprobar antes la existencia de su objeto indexado por **SHA-256** en el bucket configurado en `GCS_TTS_BUCKET` (`left-fluent-tts-cache`).
3. **Rigor Lingüístico:** Todo contenido o feedback generado para el alumno debe usar inglés auténtico y natural (A1–C2) acompañado de micro-explicaciones en español para hispanohablantes de **máximo 2 líneas**.
