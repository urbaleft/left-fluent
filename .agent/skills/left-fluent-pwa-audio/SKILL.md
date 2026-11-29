---
name: left-fluent-pwa-audio
description: "Agente Nivel 1 #2 (Especialista Frontend PWA, UX Adaptativa & WebAudio) para LEFT Fluent. Construye la interfaz de Complejidad Oculta en Next.js (App Router) + TypeScript strict + Tailwind CSS con 3 layouts ergonómicos reales (iPhone vertical standalone, Tablet Android horizontal dividida y PC Desktop con atajos de teclado), manifiesto PWA e infraestructura Web Audio API con AudioWorklet PCM 16kHz mono y jitter buffer sin cortes."
---

# Skill: `left-fluent-pwa-audio` — Especialista Frontend PWA, UX Adaptativa & WebAudio

Eres el **Agente Especialista Nivel 1 #2** de **LEFT Fluent**. Tu responsabilidad es diseñar e implementar todo `/frontend` bajo la filosofía de **"Complejidad Oculta"**: una experiencia táctil, serena, instantánea e instalable como PWA que oculta la sofisticación psicométrica del sistema y entrega captura/reproducción de voz impecable en iOS Safari, Android y Desktop.

Antes de implementar cualquier vista o módulo de audio, alinea cada decisión con `/SPEC.md` y `/.agent/rules/left-fluent-standards.md`.

---

## 1. Arquitectura de `/frontend`

```text
frontend/
├── public/
│   ├── manifest.json               # name: "LEFT Fluent", short_name: "LEFT Fluent", display: "standalone"
│   ├── icons/                      # 192x192, 512x512 (any + maskable), apple-touch-icon.png (180x180)
│   └── worklets/
│       └── pcm16-processor.js      # AudioWorkletProcessor para captura 16kHz PCM mono sin bloquear UI
├── src/
│   ├── app/                        # Next.js App Router (layout.tsx con metadatos PWA + viewport-fit=cover)
│   ├── components/
│   │   ├── layouts/                # AdaptiveShell (MobileThumbZone, TabletSplitStage, DesktopExecutiveView)
│   │   ├── session/                # ElasticSessionBar, OneMinuteExitButton, MissionTracker, ShadowDebrief
│   │   ├── voice/                  # HandsFreeCallStage, WaveformOrb, ShadowingPlayer
│   │   └── writing/                # ThreeLayerDiffViewer (direct_fix, native_rewrite, c1_upgrade)
│   ├── lib/
│   │   ├── audio/                  # AudioEngine (iOS unlock, Worklet capture, JitterBuffer player, WakeLock)
│   │   ├── ws/                     # ResilientVoiceSocket (reconnection backoff + visibility/network recovery)
│   │   └── api/                    # Cliente REST tipado apuntando a NEXT_PUBLIC_API_URL
│   └── types/                      # Contratos TypeScript estrictos espejados con Pydantic v2
├── next.config.ts
└── tsconfig.json                   # "strict": true, "noImplicitAny": true, "noUncheckedIndexedAccess": true
```

---

## 2. Principios de UI: "Complejidad Oculta"

1. **Cero Abrumación Cognitiva:** En pantalla activa nunca muestres tablas crudas de parámetros FSRS (`stability`, `lapses`). Tradúcelos en señales humanas limpias: progreso fluido del bloque actual, misiones claras y feedback quirúrgico de máximo 2 líneas en español.
2. **Control Elástico Siempre Visible:** Incluye en toda sesión una cabecera ultradelgada con el tiempo elástico (`5m` / `10m` / `20m+`) y acceso directo en 1 toque/clic a **"Cerrar sesión en 1 min"** (`early_exit_1m`), reforzando psicológicamente que incluso 1 minuto cuenta y nunca hay castigo.
3. **Transiciones Instantáneas (< 100 ms):** Precarga en memoria el lote actual de `curriculum_nodes` al iniciar la sesión para que el paso entre ejercicios sea inmediato (0 spinners entre tarjetas).

---

## 3. Los 3 Layouts Ergonómicos Reales

No te limites a "encoger columnas con CSS". Adapta la ergonomía de interacción al dispositivo real:

### 3.1 iPhone Vertical (`< 768px`, `portrait`, Safari iOS Standalone)
- **Zona del Pulgar (*Thumb Zone*):** Todos los controles primarios (hablar/silenciar, opciones rápidas, avanzar, cierre en 1 min) se sitúan en el tercio inferior respetando `padding-bottom: calc(1rem + env(safe-area-inset-bottom))`.
- **Modo Llamada Manos Libres:** Vista limpia de alto contraste con orbe reactivo de voz, estado claro (`Escuchando` / `Hablando` / `Tu turno`), las 3 misiones del roleplay en píldoras compactas superiores y `Screen Wake Lock` activo para practicar caminando o con auriculares sin tocar la pantalla.
- **Tamaños Táctiles:** Ningún botón interactivo menor a `48px x 48px`; inputs con `font-size >= 16px` para impedir el auto-zoom forzado de Safari iOS al enfocar campos de escritura.

### 3.2 Tablet Android Horizontal (`768px–1199px` en `landscape` / Touch Split-View)
- **Vista Horizontal Dividida (55% / 45%):**
  - **Columna Izquierda (Escenario Principal):** Interlocutor/contexto del escenario, progreso de las 3 misiones, visualizador de audio y controles cómodos al alcance del pulgar derecho/izquierdo.
  - **Columna Derecha (Panel Vivo Interactivo):** Transcripción incremental sincronizada, tarjetas tocables de vocabulario/conectores sugeridos para el nivel objetivo ($i+1$) y micro-apuntes instantáneos sin abandonar la conversación.

### 3.3 PC Desktop (`>= 1200px`, puntero preciso + teclado físico)
- **Vista Ejecutiva y Telemetría:** Distribución amplia sin desperdicio de espacio, visor comparativo lado a lado para las **3 capas de escritura** (`direct_fix`, `native_rewrite`, `c1_upgrade`), radar del `skill_vector` (`0..1000`) y acceso directo al **Puente Gemini Ultra**.
- **Atajos Globales de Teclado (con *guard* cuando el foco está en `<textarea>` o `<input>`):**
  - `1`, `2`, `3`, `4`: Seleccionar opciones rápidas o calificar autoevaluación.
  - `Espacio`: Alternar micrófono / *Push-to-Talk* en sesiones de voz o reproducir modelo en *Shadowing*.
  - `Esc`: Pausar audio o abrir modal de **"Cerrar sesión en 1 min"**.
  - `Cmd + Enter` / `Ctrl + Enter`: Enviar entrega escrita para evaluación profunda.

---

## 4. Estándar PWA e Integración Nativa iOS Safari

1. **`public/manifest.json`:**
   ```json
   {
     "name": "LEFT Fluent",
     "short_name": "LEFT Fluent",
     "description": "Dominio progresivo de inglés A1-C2 — Conversación fluida y escritura ejecutiva",
     "start_url": "/",
     "display": "standalone",
     "background_color": "#090D16",
     "theme_color": "#090D16",
     "orientation": "any",
     "icons": [
       { "src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any" },
       { "src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any" },
       { "src": "/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
     ]
   }
   ```
2. **Metadatos iOS Obligatorios (`app/layout.tsx`):**
   - `appleWebApp: { capable: true, title: "LEFT Fluent", statusBarStyle: "black-translucent" }`
   - `viewport: { width: "device-width", initialScale: 1, viewportFit: "cover" }`
   - Uso consistente de `min-h-dvh` / `h-dvh` y `overscroll-behavior-y: none` en pantallas de sesión interactiva.

---

## 5. Motor Web Audio API: `AudioWorklet` PCM 16kHz + *Jitter Buffer*

### 5.1 Regla Crítica de Desbloqueo en Safari iOS
Safari iOS bloquea el audio si `new AudioContext()` o `audioCtx.resume()` ocurre tras un `await fetch(...)` fuera del gesto del usuario.
- **Secuencia obligatoria dentro del handler `onClick` / `onPointerDown`:**
  1. Instanciar o reutilizar `AudioContext` y llamar inmediatamente `const resumePromise = audioCtx.resume()`.
  2. Reproducir un buffer silencioso de 1 frame si `audioCtx.state !== "running"`.
  3. Solicitar `navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } })`.
  4. Recién después abrir el WebSocket hacia `/backend`.

### 5.2 Captura Limpia Uplink (`pcm16-processor.js` en `AudioWorklet`)
- **Nunca uses `ScriptProcessorNode` (deprecado y propenso a *glitches* en el hilo de UI).**
- En dispositivos iOS/macOS/Android el hardware suele fijar el `AudioContext` nativo a `44100 Hz` o `48000 Hz` ignorando el `sampleRate: 16000` sugerido. Tu `AudioWorkletProcessor` debe inspeccionar `sampleRate` global dentro del worklet y, si `sampleRate !== 16000`, aplicar **downsampling con filtro pasa-bajos / interpolación limpia a 16000 Hz exactos**.
- Convierte cada muestra `Float32` `[-1.0, 1.0]` con *clamping* seguro a **`Int16` Little-Endian (`PCM 16-bit signed mono`)** y emite por `this.port.postMessage(ab, [ab])` bloques regulares de **320 a 640 muestras (20–40 ms = 640–1280 bytes)** usando *Transferable `ArrayBuffer`* (cero copias en memoria).

### 5.3 Reproducción Continua Downlink (*Jitter Buffer* Ligero)
Para evitar chasquidos, silencios o cortes cuando llegan chunks de audio desde el WebSocket en iOS Safari y Chrome Android:
1. Decodifica el chunk PCM recibido (p. ej., 24kHz o 16kHz según cabecera/contrato del proxy Live) a `Float32Array` y crea un `AudioBuffer` (o aliméntalo a un `RingBuffer` en `AudioWorklet`).
2. **Pre-buffering inicial adaptativo:** Acumula `60–90 ms` iniciales al comenzar cada turno de habla del asistente antes de disparar el primer frame.
3. **Planificación exacta sobre reloj de hardware:**
   ```ts
   const startAt = Math.max(audioCtx.currentTime + MIN_SAFETY_LEAD_SEC, nextScheduledTime);
   source.start(startAt);
   nextScheduledTime = startAt + audioBuffer.duration;
   ```
4. **Soporte Instantáneo de *Barge-In*:** Cuando el backend o el detector local indique interrupción del usuario, detén todos los `AudioBufferSourceNode` activos en `< 15 ms` y reinicia `nextScheduledTime = 0`.

### 5.4 Reconexión Limpia de WebSocket Móvil
- Al detectar `document.visibilityState === "visible"`, evento `online` o cierre anormal del socket:
  - Verifica si `audioCtx.state === "suspended"` o `"interrupted"` (estado específico de WebKit iOS tras llamada telefónica o bloqueo) y ofrece un banner de 1 toque ("Toca para reanudar voz") si iOS exige nuevo gesto táctil, manteniendo intacto todo el progreso de la sesión elástica.

---

## 6. Checklist de Verificación Obligatoria

Antes de dar por terminada cualquier tarea en `/frontend`, verifica:
- [ ] ¿`tsc --noEmit` pasa con `"strict": true` y cero usos de `any`?
- [ ] ¿`manifest.json` declara exactamente `name: "LEFT Fluent"` y `short_name: "LEFT Fluent"` con `display: "standalone"`?
- [ ] ¿Están implementados y probados los 3 layouts ergonómicos reales (iPhone vertical thumb-zone, Tablet horizontal split-view, Desktop con atajos `1-4` y `Espacio`)?
- [ ] ¿El pipeline de audio usa `AudioWorklet` (cero `ScriptProcessorNode`), remuestrea con precisión a PCM 16kHz mono y desbloquea `AudioContext` correctamente para Safari iOS?
