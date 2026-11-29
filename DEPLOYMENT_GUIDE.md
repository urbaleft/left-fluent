# Publicar LEFT Fluent Gratis y Sin Tarjeta de Crédito (Paso a Paso)

¡Bienvenido! Aquí tienes la forma más sencilla de publicar **LEFT Fluent** en internet con tu propio link `https://...` para **iPhone, Tablet Android y PC**, **sin poner tarjeta de crédito** y sin saber programar.

---

## Opción A (Recomendada — $0 y Sin Tarjeta): Publicar en Render

Ya dejamos preparado un sistema **"Todo en Uno"** en GitHub (`https://github.com/urbaleft/left-fluent`) para que se instale solo.

### Paso 1: Abre Render (no pide tarjeta)
1. Entra aquí: **[https://dashboard.render.com/web/new](https://dashboard.render.com/web/new)**
2. Inicia sesión con tu botón de **Google** o **GitHub** (es gratis y no pide tarjeta).

### Paso 2: Conecta tu proyecto público
1. Elige la pestaña **"Public Git Repository"**.
2. Pega esta dirección exacta y haz clic en **Connect**:
   ```text
   https://github.com/urbaleft/left-fluent
   ```

### Paso 3: Elige el plan Gratis ($0)
1. Baja hasta la sección **Instance Type** y selecciona **Free ($0 / month)**.

### Paso 4: Pega tus datos en el botón "Add from .env"
1. Baja un poco más hasta **Environment Variables** y haz clic en el botón **"Add from .env"**.
2. Pega este bloque cambiando únicamente las 2 primeras líneas por tu link de **Neon** y tu clave de **Gemini**:
   ```env
   DATABASE_URL=PEGA_AQUI_TU_LINK_DE_NEON
   GEMINI_API_KEY=PEGA_AQUI_TU_CLAVE_DE_GEMINI
   ENVIRONMENT=production
   JWT_SECRET=left_fluent_clave_segura_personal_2026_x9k2m7p4q8w1z5
   GEMINI_LIVE_MODEL=gemini-2.5-flash-native-audio-preview-12-2025
   GEMINI_FAST_MODEL=gemini-2.5-flash
   GEMINI_PRO_MODEL=gemini-2.5-pro
   GEMINI_TTS_MODEL=gemini-2.5-flash-preview-tts
   GCS_TTS_BUCKET=left-fluent-tts-cache
   ```
   *(Nota: Puedes pegar tu link de Neon tal cual sale en pantalla, empiece por `postgresql://...` o `psql '...'`; el sistema lo limpia automáticamente).*

### Paso 5: Presiona "Deploy Web Service"
1. Haz clic en el botón negro **"Deploy Web Service"** al final de la página y espera unos 3 a 5 minutos mientras se construye.
2. Arriba aparecerá tu link público `https://left-fluent-...onrender.com`.
3. Ábrelo en **Safari** desde tu iPhone -> toca **Compartir** -> **Agregar a inicio**, ¡y tendrás tu app **LEFT Fluent** a pantalla completa!

---

## Opción B (Avanzada / Corporativa con Facturación): Google Cloud Run

Si en el futuro cuentas con una cuenta corporativa de Google Cloud con facturación activa, puedes usar el asistente automático desde Google Cloud Shell:

```bash
chmod +x publicar_facil.sh && ./publicar_facil.sh
```
