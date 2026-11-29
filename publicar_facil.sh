#!/usr/bin/env bash
# ==============================================================================
# Asistente Guiado Sin Código para Publicar LEFT Fluent en Google Cloud
# ==============================================================================
set -euo pipefail

echo "======================================================================"
echo "  ✨ ASISTENTE AUTOMÁTICO DE PUBLICACIÓN — LEFT FLUENT ✨"
echo "======================================================================"
echo ""

CURRENT_PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
if [[ -z "${CURRENT_PROJECT}" || "${CURRENT_PROJECT}" == "(unset)" ]]; then
  echo "Escribe el ID de tu proyecto de Google Cloud y presiona Enter:"
  read -r CURRENT_PROJECT
fi

echo "✅ Proyecto Google Cloud detectado: ${CURRENT_PROJECT}"
echo ""
echo "PASO 1 DE 2: Pega tu clave de Gemini (la obtienes gratis en https://aistudio.google.com/apikey )"
read -rsp "👉 Clave Gemini API (no se verá al pegar por seguridad, presiona Enter al pegar): " INPUT_GEMINI_KEY
echo ""

if [[ -z "${INPUT_GEMINI_KEY}" ]]; then
  echo "❌ No pegaste ninguna clave. Vuelve a ejecutar ./publicar_facil.sh cuando la tengas."
  exit 1
fi

echo ""
echo "PASO 2 DE 2: Pega la dirección de tu base de datos gratuita de https://neon.tech"
echo "   (Ejemplo: postgresql://usuario:clave@ep-xxx.aws.neon.tech/neondb?sslmode=require)"
read -rp "👉 Link de base de datos: " RAW_DB_URL

if [[ -z "${RAW_DB_URL}" ]]; then
  echo "❌ No pegaste el link de la base de datos. Vuelve a ejecutar ./publicar_facil.sh cuando lo tengas."
  exit 1
fi

# Limpiar automáticamente formato "psql 'postgresql://...'" de Neon si copió el snippet directo
STRIPPED_DB_URL="$(echo "${RAW_DB_URL}" | sed -E "s/^[[:space:]]*psql[[:space:]]+//; s/^['\"]+//; s/['\"]+[[:space:]]*$//")"
CLEAN_DB_URL="${STRIPPED_DB_URL/#postgres:\/\//postgresql+asyncpg:\/\/}"
CLEAN_DB_URL="${CLEAN_DB_URL/#postgresql:\/\//postgresql+asyncpg:\/\/}"
CLEAN_DB_URL="${CLEAN_DB_URL/sslmode=require/ssl=require}"
CLEAN_DB_URL="${CLEAN_DB_URL/&channel_binding=require/}"
CLEAN_DB_URL="${CLEAN_DB_URL/?channel_binding=require&/?}"
CLEAN_DB_URL="${CLEAN_DB_URL/?channel_binding=require/}"

AUTO_JWT_SECRET="$(openssl rand -hex 32)"
SAFE_PROJECT_SLUG="$(echo "${CURRENT_PROJECT}" | tr '[:upper:]_' '[:lower:]-' | tr -cd 'a-z0-9-')"
AUTO_BUCKET="left-fluent-tts-${SAFE_PROJECT_SLUG}"

cat > .env.production <<EOF
GCP_PROJECT_ID="${CURRENT_PROJECT}"
GCP_REGION="us-central1"
DATABASE_URL="${CLEAN_DB_URL}"
JWT_SECRET="${AUTO_JWT_SECRET}"
GEMINI_API_KEY="${INPUT_GEMINI_KEY}"
GEMINI_LIVE_MODEL="gemini-2.5-flash-native-audio-preview-12-2025"
GEMINI_FAST_MODEL="gemini-2.5-flash"
GEMINI_PRO_MODEL="gemini-2.5-pro"
GEMINI_TTS_MODEL="gemini-2.5-flash-preview-tts"
GCS_TTS_BUCKET="${AUTO_BUCKET}"
MAX_LIVE_MINUTES_PER_SESSION="15"
EOF

echo ""
echo "🚀 ¡Todo configurado automáticamente! Iniciando publicación en Google Cloud..."
chmod +x ./deploy_cloud.sh ./backend/entrypoint.sh
./deploy_cloud.sh .env.production
