#!/usr/bin/env bash
# ==============================================================================
# LEFT Fluent (v1.0) — 1-Click Automated Deployment to Google Cloud Run
# ==============================================================================
# Usage:
#   chmod +x deploy_cloud.sh
#   ./deploy_cloud.sh .env.production
# ==============================================================================

set -euo pipefail

ENV_FILE="${1:-.env.production}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "❌ Error: No se encontró el archivo '${ENV_FILE}'."
  echo "   Crea '${ENV_FILE}' siguiendo DEPLOYMENT_GUIDE.md antes de desplegar."
  exit 1
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "❌ Error: 'gcloud' CLI no está instalado o no está en el PATH."
  echo "   Ejecuta este script desde Google Cloud Shell o instala Google Cloud SDK."
  exit 1
fi

echo "🔹 [1/6] Cargando y validando configuración desde '${ENV_FILE}'..."
set -a
# shellcheck disable=SC1090
source "${ENV_FILE}"
set +a

REQUIRED_VARS=(
  "GCP_PROJECT_ID"
  "GCP_REGION"
  "DATABASE_URL"
  "JWT_SECRET"
  "GEMINI_API_KEY"
  "GEMINI_LIVE_MODEL"
  "GEMINI_FAST_MODEL"
  "GEMINI_PRO_MODEL"
  "GEMINI_TTS_MODEL"
  "GCS_TTS_BUCKET"
)

for var_name in "${REQUIRED_VARS[@]}"; do
  val="${!var_name:-}"
  if [[ -z "${val}" ]]; then
    echo "❌ Error: La variable obligatoria '${var_name}' está vacía en '${ENV_FILE}'."
    exit 1
  fi
done

MAX_LIVE_MINUTES_PER_SESSION="${MAX_LIVE_MINUTES_PER_SESSION:-15}"
AR_REPO_NAME="${AR_REPO_NAME:-left-fluent}"
API_SERVICE_NAME="${API_SERVICE_NAME:-left-fluent-api}"
WEB_SERVICE_NAME="${WEB_SERVICE_NAME:-left-fluent-web}"
IMAGE_TAG="$(date +%Y%m%d-%H%M%S)"

gcloud config set project "${GCP_PROJECT_ID}" >/dev/null

echo "🔹 [2/6] Habilitando APIs de Google Cloud..."
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  --project="${GCP_PROJECT_ID}"

echo "🔹 [3/6] Aprovisionando Artifact Registry, Bucket TTS SHA-256 y Secret Manager..."
if ! gcloud artifacts repositories describe "${AR_REPO_NAME}" \
  --location="${GCP_REGION}" --project="${GCP_PROJECT_ID}" >/dev/null 2>&1; then
  gcloud artifacts repositories create "${AR_REPO_NAME}" \
    --repository-format=docker \
    --location="${GCP_REGION}" \
    --description="LEFT Fluent Cloud Run container images" \
    --project="${GCP_PROJECT_ID}"
fi

if ! gcloud storage buckets describe "gs://${GCS_TTS_BUCKET}" \
  --project="${GCP_PROJECT_ID}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${GCS_TTS_BUCKET}" \
    --location="${GCP_REGION}" \
    --uniform-bucket-level-access \
    --project="${GCP_PROJECT_ID}"
fi

upsert_secret() {
  local secret_name="$1"
  local secret_value="$2"
  if ! gcloud secrets describe "${secret_name}" --project="${GCP_PROJECT_ID}" >/dev/null 2>&1; then
    gcloud secrets create "${secret_name}" \
      --replication-policy="automatic" \
      --project="${GCP_PROJECT_ID}" >/dev/null
  fi
  printf "%s" "${secret_value}" | gcloud secrets versions add "${secret_name}" \
    --data-file=- \
    --project="${GCP_PROJECT_ID}" >/dev/null
}

upsert_secret "left-fluent-database-url" "${DATABASE_URL}"
upsert_secret "left-fluent-jwt-secret" "${JWT_SECRET}"
upsert_secret "left-fluent-gemini-api-key" "${GEMINI_API_KEY}"

PROJECT_NUMBER="$(gcloud projects describe "${GCP_PROJECT_ID}" --format='value(projectNumber)')"
RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

for secret_id in "left-fluent-database-url" "left-fluent-jwt-secret" "left-fluent-gemini-api-key"; do
  gcloud secrets add-iam-policy-binding "${secret_id}" \
    --member="serviceAccount:${RUNTIME_SA}" \
    --role="roles/secretmanager.secretAccessor" \
    --project="${GCP_PROJECT_ID}" >/dev/null
done

gcloud storage buckets add-iam-policy-binding "gs://${GCS_TTS_BUCKET}" \
  --member="serviceAccount:${RUNTIME_SA}" \
  --role="roles/storage.objectAdmin" >/dev/null

API_IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO_NAME}/${API_SERVICE_NAME}:${IMAGE_TAG}"
WEB_IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO_NAME}/${WEB_SERVICE_NAME}:${IMAGE_TAG}"

echo "🔹 [4/6] Construyendo y desplegando Backend (${API_SERVICE_NAME}) en Cloud Run..."
gcloud builds submit ./backend \
  --tag "${API_IMAGE}" \
  --project="${GCP_PROJECT_ID}"

gcloud run deploy "${API_SERVICE_NAME}" \
  --image="${API_IMAGE}" \
  --region="${GCP_REGION}" \
  --platform=managed \
  --allow-unauthenticated \
  --port=8080 \
  --cpu=1 \
  --memory=512Mi \
  --timeout=900 \
  --session-affinity \
  --min-instances=0 \
  --max-instances=3 \
  --set-secrets="DATABASE_URL=left-fluent-database-url:latest,JWT_SECRET=left-fluent-jwt-secret:latest,GEMINI_API_KEY=left-fluent-gemini-api-key:latest" \
  --set-env-vars="ENVIRONMENT=production,GEMINI_LIVE_MODEL=${GEMINI_LIVE_MODEL},GEMINI_FAST_MODEL=${GEMINI_FAST_MODEL},GEMINI_PRO_MODEL=${GEMINI_PRO_MODEL},GEMINI_TTS_MODEL=${GEMINI_TTS_MODEL},GCS_TTS_BUCKET=${GCS_TTS_BUCKET},MAX_LIVE_MINUTES_PER_SESSION=${MAX_LIVE_MINUTES_PER_SESSION}" \
  --project="${GCP_PROJECT_ID}"

API_URL="$(gcloud run services describe "${API_SERVICE_NAME}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT_ID}" \
  --format='value(status.url)')"
WS_URL="${API_URL/#https:/wss:}"

echo "   ✅ Backend activo en: ${API_URL}"

echo "🔹 [5/6] Construyendo y desplegando Frontend PWA (${WEB_SERVICE_NAME}) conectado a ${API_URL}..."
TMP_CB_CONFIG="$(mktemp /tmp/cloudbuild-web-XXXXXX.yaml)"
trap 'rm -f "${TMP_CB_CONFIG}"' EXIT

cat > "${TMP_CB_CONFIG}" <<EOF
steps:
  - name: 'gcr.io/cloud-builders/docker'
    args:
      - 'build'
      - '--build-arg'
      - 'NEXT_PUBLIC_API_URL=${API_URL}'
      - '--build-arg'
      - 'NEXT_PUBLIC_WS_URL=${WS_URL}'
      - '-t'
      - '${WEB_IMAGE}'
      - '.'
images:
  - '${WEB_IMAGE}'
EOF

gcloud builds submit ./frontend \
  --config="${TMP_CB_CONFIG}" \
  --project="${GCP_PROJECT_ID}"

gcloud run deploy "${WEB_SERVICE_NAME}" \
  --image="${WEB_IMAGE}" \
  --region="${GCP_REGION}" \
  --platform=managed \
  --allow-unauthenticated \
  --port=8080 \
  --cpu=1 \
  --memory=512Mi \
  --min-instances=0 \
  --max-instances=3 \
  --set-env-vars="NODE_ENV=production,NEXT_PUBLIC_API_URL=${API_URL},NEXT_PUBLIC_WS_URL=${WS_URL}" \
  --project="${GCP_PROJECT_ID}"

WEB_URL="$(gcloud run services describe "${WEB_SERVICE_NAME}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT_ID}" \
  --format='value(status.url)')"

FINAL_ALLOWED_ORIGINS="${WEB_URL}"
if [[ -n "${CUSTOM_DOMAIN_ORIGIN:-}" ]]; then
  FINAL_ALLOWED_ORIGINS="${WEB_URL},${CUSTOM_DOMAIN_ORIGIN}"
fi

echo "🔹 [6/6] Cerrando perímetro CORS/WSS en ${API_SERVICE_NAME} -> ALLOWED_ORIGINS=${FINAL_ALLOWED_ORIGINS}..."
gcloud run services update "${API_SERVICE_NAME}" \
  --region="${GCP_REGION}" \
  --update-env-vars="^@^ALLOWED_ORIGINS=${FINAL_ALLOWED_ORIGINS}" \
  --project="${GCP_PROJECT_ID}" >/dev/null

echo ""
echo "=============================================================================="
echo "🚀 LEFT FLUENT (v1.0) DESPLEGADO CON ÉXITO EN GOOGLE CLOUD RUN"
echo "=============================================================================="
echo "🌐 URL Oficial PWA (iPhone / Tablet Android / PC): ${WEB_URL}"
echo "🔒 API Backend (Cloud Run Scale-to-Zero):         ${API_URL}"
echo "🪣 Caché Eterna TTS SHA-256 (GCS):                gs://${GCS_TTS_BUCKET}"
echo "=============================================================================="
