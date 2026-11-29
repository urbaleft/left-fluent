# LEFT Fluent — Especificación Maestra de Arquitectura (v1.0)

> **Ecosistema:** LEFT Corporate Ecosystem  
> **Producto:** LEFT Fluent (`v1.0`)  
> **Estado del Documento:** Fuente Única de Verdad Arquitectónica (SSOT) — Iteración 0  
> ** Naturaleza de Despliegue:** Plataforma Web Adaptativa Multiusuario 100% Cloud (PWA + Cloud Run + PostgreSQL + GCS + Gemini API)

---

## 1. Visión Ejecutiva y Filosofía de "Complejidad Oculta"

**LEFT Fluent** es una plataforma web adaptativa, multiusuario y 100% nativa en la nube diseñada para llevar a hispanohablantes desde el nivel **A1 hasta el dominio ejecutivo C2 (MCER/CEFR)** en inglés, con foco prioritario en **conversación fluida en tiempo real** y **escritura avanzada de alto impacto**.

Su principio rector de diseño e ingeniería es la **"Complejidad Oculta" (*Hidden Complexity*)**:

- **Por fuera (Experiencia del Usuario):** Una interfaz minimalista, táctil, silenciosa en fricción cognitiva y con respuesta instantánea. El usuario entra, pulsa un botón y practica en sesiones elásticas que respetan su energía, su tiempo real disponible y su dispositivo activo.
- **Por debajo (Ingeniería y Pedagogía):** Un motor matemático, lingüístico y distribuido de alta precisión que gobierna cada segundo de exposición mediante:
  - Vectorización continua de habilidades (`0..1000` en 5 ejes lingüísticos).
  - Planificación de memoria a largo plazo con **FSRS (*Free Spaced Repetition Scheduler*)** acoplado a una **Matriz de Triple Estado de Dominio** (reconocimiento pasivo, verificación escrita y verificación oral).
  - Contabilidad persistente de errores reales de producción (`error_ledger`) capturados sin interrumpir el flujo comunicativo.
  - Currículo pre-compilado en JSON estricto con carga en **0 ms** y **0 gasto de tokens en vivo**.
  - Evaluación escrita multicapa y síntesis neuronal de voz cacheada criptográficamente por **SHA-256**.

---

## 2. Experiencia Multidispositivo Real (PWA Instalable)

LEFT Fluent se construye como una **Progressive Web App (PWA)** de primera clase, instalable sin pasar por tiendas de aplicaciones y con adaptación ergonómica real según capacidades físicas de entrada, orientación y tamaño de pantalla:

| Factor de Forma | Entorno Objetivo | Ergonomía e Interacción Obligatoria |
| :--- | :--- | :--- |
| **iPhone (Vertical)** | iOS Safari en modo `standalone` | Controles primarios anclados en el tercio inferior (*thumb zone*), áreas táctiles `>= 48x48px`, soporte estricto de `env(safe-area-inset-*)`, desbloqueo explícito de `AudioContext` en gesto táctil, reproducción `playsinline`, `WakeLock` activo y **Modo Llamada Manos Libres** para hablar con el teléfono en mesa o auriculares. |
| **Tablet Android (Horizontal)** | Chrome / Edge Android PWA | **Vista Horizontal Dividida (*Split-View*)**: panel izquierdo (`55%–60%`) con el escenario conversacional, control de voz y misiones activas; panel derecho (`40%–45%`) interactivo en vivo con transcripción sincronizada, vocabulario tocable, conectores sugeridos y micro-notas. |
| **PC Desktop** | Chrome / Safari / Edge / Firefox | **Vista Ejecutiva de Productividad**: interfaz panorámica con telemetría detallada del vector CEFR, radar de habilidades, editor de escritura cómodo y **atajos globales de teclado** (`1`–`4` para selección rápida, `Espacio` para hablar / Push-to-Talk, `Esc` para pausa/cierre rápido, `Cmd/Ctrl + Enter` para evaluar escritura). |

### Manifiesto PWA (`manifest.json`)
Configuración mínima innegociable en `/frontend/public/manifest.json` (o ruta nativa `app/manifest.ts` de Next.js):
- `name`: `"LEFT Fluent"`
- `short_name`: `"LEFT Fluent"`
- `display`: `"standalone"`
- `start_url`: `"/"`
- Soporte completo de iconos `any` y `maskable` + `apple-touch-icon` para pantalla de inicio en iOS.

---

## 3. Arquitectura y Stack Tecnológico 100% Cloud

```mermaid
flowchart LR
    subgraph Client["Cliente Multidispositivo (PWA)"]
        UI["Next.js App Router + Tailwind CSS"]
        WA["Web Audio API (AudioWorklet 16kHz PCM + Jitter Buffer)"]
    end

    subgraph CloudRun["Google Cloud Run (/backend)"]
        API["FastAPI Async (Python 3.12)"]
        FSRS["Motor FSRS + Sesiones Elásticas 70/30"]
        WSP["Proxy WebSocket Seguro + Async Tool Calling"]
    end

    subgraph Data["Persistencia & Caché Cloud"]
        DB[("PostgreSQL: left_fluent_db\n(SQLAlchemy 2.0 Async + Alembic)")]
        GCS[("Google Cloud Storage\ngs://left-fluent-tts-cache (SHA-256)")]
    end

    subgraph AI["Google Gemini (SDK exclusivo google-genai)"]
        LIVE["GEMINI_LIVE_MODEL"]
        FAST["GEMINI_FAST_MODEL"]
        PRO["GEMINI_PRO_MODEL"]
        TTS["GEMINI_TTS_MODEL"]
    end

    UI <-->|"HTTPS REST JSON (JWT)"| API
    WA <-->|"WSS PCM 16kHz + Eventos"| WSP
    API --> FSRS
    API <--> DB
    WSP <--> DB
    API <--> GCS
    WSP <-->|"Bidirectional Stream + Tools"| LIVE
    API --> FAST
    API --> PRO
    API -->|"Solo en Cache Miss"| TTS
```

### 3.1 `/frontend` — Cliente Web y Motor de Audio
- **Framework:** Next.js (App Router) + React + TypeScript (`strict: true`).
- **Estilos:** Tailwind CSS con tokens de diseño orientados a claridad tipográfica, alto contraste legible y cero ruido visual.
- **PWA:** `manifest.json` (`name: "LEFT Fluent"`, `short_name: "LEFT Fluent"`), metadatos iOS standalone y gestión resiliente de conectividad.
- **Audio en Tiempo Real:** **Web Audio API** pura mediante `AudioWorklet` dedicado:
  - **Captura (Uplink):** Entrada de micrófono mono con cancelación de eco y supresión de ruido, remuestreada limpiamente a **PCM 16kHz, 16-bit signed integer (`Int16Array`)** en chunks de baja latencia (20–40 ms).
  - **Reproducción (Downlink):** Reproducción continua sin cortes mediante *jitter buffer* ligero programado sobre `AudioContext.currentTime`, compatible con *barge-in* (interrupción natural del usuario) en iOS Safari y Chrome Android.

### 3.2 `/backend` — API Asíncrona y Orquestación en Cloud Run
- **Runtime y Framework:** Python 3.12 + **FastAPI** (100% asíncrono) empaquetado en contenedor sin estado para **Google Cloud Run**.
- **Acceso a Datos y Migraciones:** **SQLAlchemy 2.0 (`AsyncSession` + `asyncpg`)** + **Alembic** para control estricto de migraciones de esquema + **Pydantic v2** para contratos de entrada/salida.
- **Seguridad:** Autenticación JWT / OAuth2 Bearer, contraseñas con hash criptográfico robusto (Argon2id / bcrypt), validación de origen en WebSockets y aislamiento total de credenciales de IA en el servidor.

### 3.3 Capa de IA — Gobernanza del SDK `google-genai`

> [!IMPORTANT]
> **REGLA ARQUITECTÓNICA INNEGOCIABLE:**  
> 1. Se utilizará **exclusivamente** el SDK oficial `google-genai` (`from google import genai`). Queda prohibido el paquete deprecado `google-generativeai`.  
> 2. **PROHIBIDO fijar nombres de modelos en código duro (*hardcoding*).** Todo identificador de modelo entra estrictamente por variables de entorno validadas al inicio del proceso.  
> 3. La `GEMINI_API_KEY` jamás se expone al navegador ni viaja al cliente.

| Variable de Entorno | Rol Arquitectónico en LEFT Fluent | Patrón de Invocación |
| :--- | :--- | :--- |
| `GEMINI_LIVE_MODEL` | Conversación bidireccional de voz en baja latencia + *Async Tool Calling* para registrar errores y verificar misiones en caliente. | Proxy WebSocket en `/backend` (`client.aio.live.connect`) |
| `GEMINI_FAST_MODEL` | Micro-evaluaciones rápidas, recalibración del Test Adaptativo Inicial (CAT), etiquetado ágil de errores y ensamblado dinámico de colas. | Llamadas asíncronas con `response_schema` JSON (Pydantic) |
| `GEMINI_PRO_MODEL` | Evaluación profunda de escritura avanzada (especialmente B2/C1/C2) en **3 capas** estilísticas con rúbrica numérica detallada. | Llamadas estructuradas asíncronas con salida JSON estricta |
| `GEMINI_TTS_MODEL` | Síntesis de voz neuronal de alta naturalidad para nodos curriculares, ejemplos y *Shadowing*. | Invocado **solo en cache-miss** tras consultar hash **SHA-256** en GCS (`left-fluent-tts-cache`) |

#### Estrategia de Caché TTS Determinista (Google Cloud Storage)
1. Antes de sintetizar cualquier enunciado, el backend normaliza el texto (`trim` + colapso de espacios + perfil de voz + velocidad) y calcula `hash = sha256(canonical_payload)`.
2. Verifica si `gs://left-fluent-tts-cache/{hash}.pcm` (o contenedor definido `.wav`/`.mp3`) existe en el bucket configurado en `GCS_TTS_BUCKET` (`left-fluent-tts-cache`).
3. **Cache Hit:** Sirve el audio inmediatamente desde GCS/CDN sin invocar `GEMINI_TTS_MODEL` (**0 tokens, ~0 ms de síntesis**).
4. **Cache Miss:** Genera el audio con `GEMINI_TTS_MODEL`, lo transmite al cliente y lo persiste de forma asíncrona e inmutable en `left-fluent-tts-cache`.

---

## 4. Base de Datos PostgreSQL (`left_fluent_db` — 7 Tablas Nucleares)

El modelo relacional se mantiene deliberadamente compacto, normalizado donde exige integridad transaccional y apoyado en `JSONB` tipado donde aporta velocidad de lectura de 0 ms.

### 4.1 Tabla 1: `users`
Identidad, preferencias lingüísticas y meta diaria base del alumno.
- `id`: `UUID` (PK, `default uuid4`)
- `email`: `VARCHAR(255)` (`UNIQUE`, `NOT NULL`, indexado en minúsculas)
- `password_hash`: `VARCHAR(255)` (`NOT NULL`)
- `display_name`: `VARCHAR(120)` (`NOT NULL`)
- `native_lang`: `VARCHAR(10)` (`NOT NULL`, `DEFAULT 'es'`)
- `daily_goal_minutes`: `INTEGER` (`NOT NULL`, `DEFAULT 10`, ej. `5`, `10`, `20`)
- `created_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)

### 4.2 Tabla 2: `skill_vectors`
Estado psicométrico multidimensional por usuario y evolución histórica semanal.
- `id`: `UUID` (PK)
- `user_id`: `UUID` (`FK -> users.id ON DELETE CASCADE`, `UNIQUE`, `NOT NULL`)
- `listening`: `INTEGER` (`NOT NULL`, rango `0..1000`, `CHECK (listening BETWEEN 0 AND 1000)`)
- `speaking`: `INTEGER` (`NOT NULL`, rango `0..1000`, `CHECK (speaking BETWEEN 0 AND 1000)`)
- `writing`: `INTEGER` (`NOT NULL`, rango `0..1000`, `CHECK (writing BETWEEN 0 AND 1000)`)
- `grammar`: `INTEGER` (`NOT NULL`, rango `0..1000`, `CHECK (grammar BETWEEN 0 AND 1000)`)
- `lexical_range`: `INTEGER` (`NOT NULL`, rango `0..1000`, `CHECK (lexical_range BETWEEN 0 AND 1000)`)
- `cefr_level`: `VARCHAR(2)` (`NOT NULL`, `CHECK (cefr_level IN ('A1','A2','B1','B2','C1','C2'))`)
- `weekly_history`: `JSONB` (`NOT NULL`, `DEFAULT '[]'::jsonb` — arreglo cronológico de snapshots semanales `{week_iso, listening, speaking, writing, grammar, lexical_range, cefr_level}`)
- `updated_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)

> **Escala de Referencia `0..1000` <-> MCER:**  
> `A1`: `0–166` | `A2`: `167–333` | `B1`: `334–500` | `B2`: `501–666` | `C1`: `667–833` | `C2`: `834–1000`.  
> El nivel consolidado `cefr_level` pondera las 5 dimensiones penalizando cuellos de botella severos en producción (`speaking` y `writing`).

### 4.3 Tabla 3: `curriculum_nodes`
Catálogo curricular pre-generado y validado en JSON estricto para **carga en 0 ms** sin consumo de API de IA en tiempo de ejecución.
- `id`: `UUID` (PK)
- `node_slug`: `VARCHAR(120)` (`UNIQUE`, `NOT NULL`, ej. `b2-speaking-executive-pushback-01`)
- `cefr_level`: `VARCHAR(2)` (`NOT NULL`, indexado: `'A1'..'C2'`)
- `skill_focus`: `VARCHAR(24)` (`NOT NULL`, indexado: `'listening' | 'speaking' | 'writing' | 'grammar' | 'lexical_range'`)
- `order_index`: `INTEGER` (`NOT NULL`, orden secuencial dentro de `(cefr_level, skill_focus)`)
- `title`: `VARCHAR(200)` (`NOT NULL`)
- `node_payload`: `JSONB` (`NOT NULL` — estructura validada por Pydantic con contexto real, estructuras meta, micro-explicación en español `<= 2 líneas`, ejercicios, misiones de roleplay y consignas de escritura)
- `created_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)
- *Índice compuesto:* `(cefr_level, skill_focus, order_index)`

### 4.4 Tabla 4: `srs_items`
Motor matemático **FSRS** unido a la **Matriz de Triple Estado de Dominio** por usuario e ítem lingüístico.
- `id`: `UUID` (PK)
- `user_id`: `UUID` (`FK -> users.id ON DELETE CASCADE`, `NOT NULL`)
- `curriculum_node_id`: `UUID` (`FK -> curriculum_nodes.id ON DELETE SET NULL`, `NULLABLE`)
- `item_key`: `VARCHAR(160)` (`NOT NULL`, clave canónica del concepto/expresión por usuario; `UNIQUE (user_id, item_key)`)
- `item_data`: `JSONB` (`NOT NULL` — expresión objetivo, contexto real, pista en español, hash TTS)
- **Parámetros FSRS:**
  - `stability`: `DOUBLE PRECISION` (`NOT NULL`, `DEFAULT 0.0`)
  - `difficulty`: `DOUBLE PRECISION` (`NOT NULL`, `DEFAULT 0.0`)
  - `elapsed_days`: `INTEGER` (`NOT NULL`, `DEFAULT 0`)
  - `scheduled_days`: `INTEGER` (`NOT NULL`, `DEFAULT 0`)
  - `reps`: `INTEGER` (`NOT NULL`, `DEFAULT 0`)
  - `lapses`: `INTEGER` (`NOT NULL`, `DEFAULT 0`)
  - `state`: `VARCHAR(16)` (`NOT NULL`, `DEFAULT 'new'`, valores: `'new' | 'learning' | 'review' | 'relearning'`)
  - `last_review`: `TIMESTAMPTZ` (`NULLABLE`)
  - `next_review`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`, indexado junto con `user_id`)
- **Matriz de Triple Estado de Dominio:**
  - `passive_recognized`: `BOOLEAN` (`NOT NULL`, `DEFAULT false` — comprende la estructura en escucha/lectura)
  - `written_verified`: `BOOLEAN` (`NOT NULL`, `DEFAULT false` — la produce correctamente por escrito sin ayuda)
  - `spoken_verified`: `BOOLEAN` (`NOT NULL`, `DEFAULT false` — la emplea espontáneamente en voz viva)

> **Regla de Dominio Real:** Un ítem puede tener alta `stability` en reconocimiento pasivo, pero el planificador seguirá inyectándolo en misiones de escritura o conversación hasta que `passive_recognized AND written_verified AND spoken_verified` sean `true`.

### 4.5 Tabla 5: `error_ledger`
Libro mayor persistente de errores reales cometidos por el alumno en voz o escritura.
- `id`: `UUID` (PK)
- `user_id`: `UUID` (`FK -> users.id ON DELETE CASCADE`, `NOT NULL`)
- `modality`: `VARCHAR(16)` (`NOT NULL`, `'speaking' | 'writing'`)
- `raw_input`: `TEXT` (`NOT NULL` — enunciado exacto producido por el alumno)
- `corrected_form`: `TEXT` (`NOT NULL` — forma natural corregida en inglés)
- `grammar_rule_tag`: `VARCHAR(100)` (`NOT NULL`, indexado — ej. `depend_on_preposition`, `present_perfect_duration`, `c1_subjunctive_register`)
- `explanation_es`: `TEXT` (`NOT NULL` — micro-explicación contrastiva en español, máximo 2 líneas)
- `occurrences`: `INTEGER` (`NOT NULL`, `DEFAULT 1` — incrementa ante recurrencia del mismo patrón)
- `resolved`: `BOOLEAN` (`NOT NULL`, `DEFAULT false` — pasa a `true` solo tras demostraciones consistentes libres de error en sesiones posteriores)
- `last_seen_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)
- `created_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)
- *Índice operativo:* `(user_id, resolved, occurrences DESC)`

### 4.6 Tabla 6: `writing_submissions`
Entregas escritas del usuario y su radiografía estilística en **3 capas** con rúbrica cuantitativa.
- `id`: `UUID` (PK)
- `user_id`: `UUID` (`FK -> users.id ON DELETE CASCADE`, `NOT NULL`)
- `curriculum_node_id`: `UUID` (`FK -> curriculum_nodes.id ON DELETE SET NULL`, `NULLABLE`)
- `prompt_text`: `TEXT` (`NOT NULL`)
- `original_text`: `TEXT` (`NOT NULL`)
- **Evaluación JSON en 3 Capas (`evaluation_json: JSONB NOT NULL`):**
  1. `direct_fix`: Corrección mínima gramatical y ortográfica preservando la voz exacta del alumno.
  2. `native_rewrite`: Reescritura idiomática natural tal como la redactaría un hablante nativo culto hoy.
  3. `c1_upgrade`: Elevación ejecutiva/avanzada (C1/C2) con cohesión superior, precisión léxica y matiz diplomático, incluyendo notas breves en español de los cambios clave.
- **Rúbrica Numérica (`0..100`):**
  - `cohesion`: `SMALLINT` (`NOT NULL`, `CHECK (cohesion BETWEEN 0 AND 100)`)
  - `lexical_richness`: `SMALLINT` (`NOT NULL`, `CHECK (lexical_richness BETWEEN 0 AND 100)`)
  - `grammatical_accuracy`: `SMALLINT` (`NOT NULL`, `CHECK (grammatical_accuracy BETWEEN 0 AND 100)`)
  - `naturalness`: `SMALLINT` (`NOT NULL`, `CHECK (naturalness BETWEEN 0 AND 100)`)
- `created_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)

### 4.7 Tabla 7: `session_logs`
Trazabilidad completa de sesiones elásticas y sincronizaciones del Puente Gemini Ultra.
- `id`: `UUID` (PK)
- `user_id`: `UUID` (`FK -> users.id ON DELETE CASCADE`, `NOT NULL`)
- `session_type`: `VARCHAR(32)` (`NOT NULL`, valores: `'diagnostic_cat' | 'express_5m' | 'standard_10m' | 'immersion_20m_plus' | 'early_exit_1m' | 'gemini_ultra_import'`)
- `duration_seconds`: `INTEGER` (`NOT NULL`, `DEFAULT 0`)
- `summary_payload`: `JSONB` (`NOT NULL` — bloques completados, deltas en `skill_vectors`, ítems FSRS actualizados, misiones cumplidas y metadatos de importación del Puente Gemini Ultra cuando aplique)
- `started_at`: `TIMESTAMPTZ` (`NOT NULL`, `DEFAULT now()`)
- `completed_at`: `TIMESTAMPTZ` (`NULLABLE`)

---

## 5. Motores Pedagógicos y Operativos Clave

### 5.1 Test Adaptativo Inicial (CAT — 4 Minutos Exactos)
En el primer ingreso, ningún usuario responde cuestionarios largos ni elige su nivel a ciegas. Ejecuta un diagnóstico bimodal de **4 minutos**:
1. **Fase Interactiva Adaptativa (2.5 minutos):** Secuencia rápida de micro-retos (reconocimiento léxico-sintáctico en contexto, audio corto cacheado y completado funcional). Un algoritmo adaptativo tipo IRT/Elo asistido por `GEMINI_FAST_MODEL` ajusta la dificultad ítem a ítem (`A1 <-> C2`) convergiendo rápidamente en el techo receptivo y gramatical.
2. **Entrevista Diagnóstica de Voz (90 segundos):** Conversación guiada en vivo mediante `GEMINI_LIVE_MODEL` con progresión dinámica de complejidad. Evalúa fluidez real, agilidad de respuesta, riqueza léxica oral y control gramatical bajo presión comunicativa.
3. **Resultado:** Inicializa `skill_vectors` detectando **brechas asimétricas** frecuentes (por ejemplo: comprensión/gramática en `B2 = 580`, pero `speaking = 290 (A2)`), posicionando la cola inicial exactamente en la frontera productiva del alumno.

### 5.2 Motor de Sesiones Elásticas (Base 10 Minutos) y Ley 70/30 ($i+1$)
La unidad atómica de hábito diario es la **Sesión Estándar de 10 minutos**, dividida en 4 micro-bloques encadenados sin fricción:

```
[ 2 min: Rescate de Errores ] -> [ 3 min: Input Nuevo (0 ms) ] -> [ 3 min: Conversación Viva ] -> [ 2 min: Escritura Activa ]
```

1. **Minutos 0–2 (Rescate Quirúrgico):** Ataque directo a entradas activas de `error_ledger` (`resolved = false`) e ítems `srs_items` vencidos (`next_review <= now()`).
2. **Minutos 2–5 (Input Nuevo Estructurado):** Carga instantánea (0 ms) desde `curriculum_nodes` con ejemplos reales y audio TTS cacheado en GCS.
3. **Minutos 5–8 (Conversación Viva):** Práctica oral en uno de los 3 modos conversacionales sobre `GEMINI_LIVE_MODEL` obligando a activar en voz el material visto.
4. **Minutos 8–10 (Producción Escrita Focalizada):** Micro-redacción de cierre evaluada en 3 capas (`GEMINI_PRO_MODEL` / `GEMINI_FAST_MODEL` según nivel y profundidad requerida).

#### Elasticidad en Caliente y Salida Limpia en 1 Minuto
- **Modos de Sesión:** `express_5m` (condensa rescate + voz/input esencial), `standard_10m` (flujo completo) e `immersion_20m_plus` (expande roleplays profundos y escritura C1/C2). El usuario puede expandir o contraer la sesión en curso sin penalización.
- **Botón "Cerrar sesión en 1 min" (`early_exit_1m`):** Disponible en todo momento. Si surge una reunión o imprevisto, al pulsarlo se cancela la cola restante, se lanza **un único reto relámpago de consolidación de 45–60 segundos**, se persiste atómicamente todo lo avanzado hasta ese instante en `srs_items`, `error_ledger` y `session_logs`, y se protege la adherencia diaria sin culpa ni pérdida de datos.
- **Composición Matemática 70% / 30% ($i+1$):** Toda cola de sesión se ensambla respetando estrictamente **70% de material en zona de dominio consolidado** (para ganar velocidad, fluidez y confianza automática) y **30% de fricción controlada ($i+1$)** (estructuras nuevas o errores recurrentes aún no resueltos).

### 5.3 Los 3 Modos Conversacionales
1. **Roleplay con 3 Misiones Autoverificables:**
   - Escenarios del mundo real (negociar un plazo con un cliente en Londres, resolver un *overbooking* aéreo, defender una arquitectura técnica, presentar resultados trimestrales).
   - La interfaz muestra **3 misiones concretas** (ej. *1. Rechazar diplomáticamente la fecha inicial*, *2. Usar un conector concesivo C1 como "nonetheless" o "having said that"*, *3. Cerrar acordando un entregable parcial*).
   - El backend declara funciones asíncronas (*Async Tool Calling*) en `GEMINI_LIVE_MODEL` para marcar cada misión como completada en tiempo real sin romper el personaje.
2. **Modo Sombra (*Shadow Fluency — Sin Interrupciones*):**
   - Conversación abierta de máxima naturalidad donde la IA tiene **prohibido interrumpir para corregir gramática**.
   - Mientras conversa con naturalidad, `GEMINI_LIVE_MODEL` dispara en segundo plano llamadas asíncronas (`log_silent_error`, `verify_spoken_item`) que registran silenciosamente cada desliz en `error_ledger` y entregan al final una radiografía limpia y accionable.
3. **Shadowing de Pronunciación y Conectores:**
   - Entrenamiento rítmico y prosódico: reproducción del modelo nativo desde `left-fluent-tts-cache` seguida de captura inmediata en PCM 16kHz para trabajar *connected speech*, acentuación de frase, entonación ejecutiva y automatización muscular de conectores complejos.

### 5.4 Puente Gemini Ultra (\$0 API Cost)
Diseñado para usuarios que desean sesiones extensas de práctica libre (30–60 minutos) aprovechando su suscripción personal en la app web/móvil de Gemini Ultra sin consumir cuota de API del backend de LEFT Fluent:
1. **Exportador Contextualizado (`GET / POST /api/v1/ultra-bridge/export`):**
   - Construye dinámicamente un prompt maestro auto-contenido que inyecta: el vector CEFR actual del alumno (`skill_vectors`), sus 5–10 errores activos más frecuentes de `error_ledger`, los `srs_items` pendientes de `spoken_verified` / `written_verified` y las reglas pedagógicas de LEFT Fluent.
   - Incluye la instrucción estricta de que, al finalizar la práctica libre en Gemini Ultra, el asistente emita un bloque JSON canónico de cierre con errores detectados, ítems verificados y desempeño observado.
2. **Importador JSON Validado (`POST /api/v1/ultra-bridge/import`):**
   - El usuario copia el bloque JSON generado al final de su conversación en Gemini Ultra y lo pega en LEFT Fluent.
   - El backend valida estrictamente el esquema con **Pydantic v2**, sanitiza entradas, actualiza `srs_items` (FSRS + estados verificados), incrementa o resuelve entradas en `error_ledger`, recalcula deltas en `skill_vectors` y guarda la auditoría en `session_logs` (`gemini_ultra_import`) con **costo \$0 de tokens API**.

---

## 6. Topología Objetivo del Proyecto (Referencia para Fase 1)

```text
/
├── SPEC.md                                          # Fuente Única de Verdad Arquitectónica (este documento)
├── .env.example                                     # Plantilla documentada de variables de entorno
├── .gitignore                                       # Exclusiones para Python 3.12, Next.js y Cloud
├── docker-compose.yml                               # Orquestación local (PostgreSQL 16 + Backend + Frontend)
├── .agent/
│   ├── rules/
│   │   └── left-fluent-standards.md                 # Reglas globales innegociables para todos los agentes
│   └── skills/
│       ├── left-fluent-architect/SKILL.md           # Agente Nivel 1 #1: Backend, Datos, FSRS & Cloud Run
│       ├── left-fluent-pwa-audio/SKILL.md           # Agente Nivel 1 #2: Frontend PWA, UX Adaptativa & WebAudio
│       └── left-fluent-curriculum-factory/SKILL.md  # Agente Nivel 1 #3: Lingüística Computacional & JSON A1-C2
├── backend/                                         # Python 3.12 + FastAPI + SQLAlchemy 2.0 Async + Alembic
└── frontend/                                        # Next.js (App Router) + TypeScript Strict + Tailwind + PWA
```
