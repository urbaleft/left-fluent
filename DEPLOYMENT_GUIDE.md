# Guía de Despliegue 1-Click en Google Cloud Run — LEFT Fluent (v1.0)

Esta guía documenta cómo publicar **LEFT Fluent** en internet en menos de 10 minutos con arquitectura **Scale-to-Zero** (`--min-instances=0`: costo `$0` de cómputo mientras nadie estudia), secretos blindados en **Google Secret Manager**, base de datos auto-inicializada (`Alembic` + **36 nodos curriculares A1–C2**) y control automático contra sesiones huérfanas de voz.

---

## Paso 1: Crear tu Base PostgreSQL Serverless en 2 Minutos

Puedes usar **Neon** (recomendado por su capa gratuita serverless y arranque instantáneo) o **Google Cloud SQL**:

### Opción A — Neon Serverless PostgreSQL (2 minutos, $0 inicial)
1. Entra en [https://neon.tech](https://neon.tech), crea un proyecto llamado `left-fluent` en la misma región cercana a tu Cloud Run (p. ej., `us-east4` / `us-central1`).
2. Copia la cadena de conexión estándar y **añade `+asyncpg`** en el esquema para SQLAlchemy 2.0 asíncrono:
   ```text
   postgresql+asyncpg://USUARIO:PASSWORD@ep-ejemplo-pooler.us-east-2.aws.neon.tech/left_fluent_db?ssl=require
   ```
   *(Nota importante: con el driver `asyncpg`, usa `?ssl=require` al final en lugar de `sslmode=require`).*

### Opción B — Google Cloud SQL para PostgreSQL 16
1. Crea una instancia ligera (`db-f1-micro` / Enterprise) y la base `left_fluent_db`.
2. Construye tu `DATABASE_URL` con `postgresql+asyncpg://USUARIO:PASSWORD@IP_O_SOCKET/left_fluent_db`.

> **Cero pasos manuales de SQL:** En el primer arranque del contenedor en Cloud Run, `backend/entrypoint.sh` ejecuta automáticamente `alembic upgrade head` (creando las 7 tablas nucleares) y puebla de forma idempotente los **36 nodos y 252 ejercicios A1–C2**.

---

## Paso 2: Crear el Archivo `.env.production` (No se sube a Git)

En la raíz del proyecto crea `.env.production` (está protegido por `.gitignore`) con tus valores reales:

```ini
# 1. Proyecto y Región de Google Cloud
GCP_PROJECT_ID="tu-proyecto-gcp-id"
GCP_REGION="us-central1"

# 2. Base de Datos PostgreSQL Asíncrona (guardada en Secret Manager)
DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@HOST/left_fluent_db?ssl=require"

# 3. Secreto Criptográfico JWT (generar con: openssl rand -hex 32)
JWT_SECRET="reemplazar_con_cadena_hexadecimal_de_64_caracteres"

# 4. Clave de Google AI Studio / Gemini API (guardada en Secret Manager, 100% oculta en servidor)
GEMINI_API_KEY="AIzaSy..."

# 5. Identificadores Vigentes de Modelos Gemini (SDK exclusivo google-genai)
# Ajustables en cualquier momento sin tocar ni recompilar código:
GEMINI_LIVE_MODEL="gemini-2.5-flash-native-audio-preview-12-2025"
GEMINI_FAST_MODEL="gemini-2.5-flash"
GEMINI_PRO_MODEL="gemini-2.5-pro"
GEMINI_TTS_MODEL="gemini-2.5-flash-preview-tts"

# 6. Bucket de Google Cloud Storage para Caché Eterna SHA-256 de Audios TTS
# (Debe ser único globalmente en GCS; el script lo crea si aún no existe)
GCS_TTS_BUCKET="left-fluent-tts-cache-tu-proyecto"

# 7. Guardián de Presupuesto Live API (corta sesiones tras 15m máx. o 90s de silencio)
MAX_LIVE_MINUTES_PER_SESSION="15"

# Opcional: si conectarás además un dominio propio (ej. https://fluent.left.corp)
# CUSTOM_DOMAIN_ORIGIN="https://fluent.left.corp"
```

---

## Paso 3: Ejecutar el Despliegue 1-Click (`./deploy_cloud.sh`)

Abre **Google Cloud Shell** (o cualquier terminal con `gcloud` autenticado):

```bash
gcloud auth login
chmod +x deploy_cloud.sh backend/entrypoint.sh
./deploy_cloud.sh .env.production
```

### ¿Qué automatiza exactamente `deploy_cloud.sh`?
1. Habilita `Cloud Run`, `Artifact Registry`, `Cloud Build`, `Cloud Storage` y `Secret Manager`.
2. Crea el repositorio Docker y el bucket `gs://$GCS_TTS_BUCKET` para que cada audio sintetizado se pague una sola vez en la historia.
3. Almacena `DATABASE_URL`, `JWT_SECRET` y `GEMINI_API_KEY` en **Secret Manager** con permisos mínimos IAM.
4. Construye y despliega **`left-fluent-api`** con `--timeout=900`, `--session-affinity`, `--min-instances=0` y `--max-instances=3`.
5. Toma automáticamente la URL HTTPS de `left-fluent-api`, compila y despliega **`left-fluent-web`** (`output: 'standalone'`) conectada a esa API/WSS, y cierra el perímetro `ALLOWED_ORIGINS` del backend únicamente hacia tu URL oficial del frontend.

---

## Paso 4: Instalación como App Nativa (PWA) en tus 3 Dispositivos

Una vez que la consola imprima tu **URL Oficial PWA (`https://left-fluent-web-...run.app`)**:

- **iPhone (Safari iOS):** Abre la URL en Safari -> verás el banner inteligente superior -> toca **Compartir** -> **Agregar a inicio**. Ábrela desde tu pantalla de inicio a pantalla completa (con soporte de Dynamic Island y audio `16kHz/24kHz`).
- **Tablet Android (Chrome):** Abre la URL en horizontal -> pulsa el botón **"Instalar App"** en la barra superior para fijarla en tu tablet con vista dividida (*Split-View*).
- **PC Desktop (Chrome / Edge):** Haz clic en **"Instalar App"** para abrir **LEFT Fluent** en ventana ejecutiva dedicada con atajos de teclado (`1–4`, `Espacio`, `Enter`, `R`).
