# LEFT Fluent (v1.0)

Plataforma web adaptativa multiusuario **100% Cloud (PWA)** para el dominio progresivo del inglés (**A1 a C2**), diseñada bajo el principio de **Complejidad Oculta** dentro del ecosistema corporativo **LEFT**.

👉 **[Publicar Gratis Sin Tarjeta en Render (Guía Paso a Paso)](./DEPLOYMENT_GUIDE.md)** · **[Crear Web Service Gratis en Render](https://dashboard.render.com/web/new)**

[![Abrir en Google Cloud Shell](https://gstatic.com/cloudssh/images/open-btn.svg)](https://ssh.cloud.google.com/cloudshell/editor?cloudshell_git_repo=https://github.com/urbaleft/left-fluent.git&cloudshell_tutorial=DEPLOYMENT_GUIDE.md)

---

## Qué incluye este repositorio

- **`/frontend`**: PWA instalable en **Next.js (App Router) + TypeScript (`strict: true`) + Tailwind CSS** con 3 diseños ergonómicos reales (**iPhone Safari standalone**, **Tablet Android dividida** y **PC Desktop con atajos**), captura `AudioWorklet` PCM 16kHz mono y reproductor 24kHz con *jitter buffer* y *barge-in*.
- **`/backend`**: API asíncrona en **Python 3.12 + FastAPI + SQLAlchemy 2.0 (`asyncpg`) + Alembic**, motor matemático **FSRS** con Matriz de Triple Dominio, **36 nodos curriculares A1–C2 (252 micro-ejercicios)** pre-generados en 0 ms, caché eterna TTS por **SHA-256** en Google Cloud Storage (con respaldo local inmediato), Guardián de Presupuesto Live API (`90s` silencio / `15m` tope) y los **4 Motores Nivel 2** sobre `google-genai`:
  1. **Diagnóstico Adaptativo CAT (4 min)** (`/placement`)
  2. **Tutor Conversacional en Vivo + 3 Modos + Async Tool Calling Silencioso** (`/live`)
  3. **Taller de Escritura Progresiva en 3 Capas C1/C2** (`/writing`)
  4. **Puente Gemini Ultra (\$0 API Cost)** (`/ultra-bridge`)
- **`Dockerfile` (Raíz Todo-en-Uno) & `DEPLOYMENT_GUIDE.md`**: Despliegue unificado gratuito **sin tarjeta de crédito** en **Render** (`< 200 MB RAM`, mismo dominio HTTPS/WSS) o despliegue corporativo en **Google Cloud Run** (`deploy_cloud.sh`).
