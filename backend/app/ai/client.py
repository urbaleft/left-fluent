"""Centralized wrapper over the official `google-genai` SDK (Phase 1 base + Phase 2 ready).

Architectural invariants:
1. Uses ONLY `from google import genai` and `from google.genai import types`.
2. NEVER hardcodes model identifiers; all models come strictly from Settings env vars.
3. NEVER exposes `GEMINI_API_KEY` outside the server process.
"""

import hashlib
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.core.config import Settings, get_settings

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def compute_tts_sha256_key(
    text: str,
    *,
    voice_profile: str = "default",
    speaking_rate: float = 1.0,
) -> str:
    """Compute canonical deterministic SHA-256 key for GCS TTS audio caching."""
    normalized_text = " ".join(text.strip().split())
    canonical = f"v1|{voice_profile.strip()}|{speaking_rate:.2f}|{normalized_text}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_genai_client(api_key: str) -> genai.Client:
    """Instantiate official google-genai Client supporting both AIza* and AQ.* (Vertex Express) keys."""
    cleaned = api_key.strip()
    if cleaned.startswith("AQ."):
        return genai.Client(vertexai=True, api_key=cleaned)
    return genai.Client(api_key=cleaned)


class GeminiGateway:
    """Safe, typed gateway around `google.genai.Client`."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client: genai.Client | None = None

    @property
    def client(self) -> genai.Client:
        """Lazily instantiate the official google-genai client."""
        if self._client is None:
            self._client = build_genai_client(self._settings.GEMINI_API_KEY)
        return self._client

    @property
    def live_model(self) -> str:
        return self._settings.GEMINI_LIVE_MODEL

    @property
    def fast_model(self) -> str:
        return self._settings.GEMINI_FAST_MODEL

    @property
    def pro_model(self) -> str:
        return self._settings.GEMINI_PRO_MODEL

    @property
    def tts_model(self) -> str:
        return self._settings.GEMINI_TTS_MODEL

    @property
    def tts_bucket_name(self) -> str:
        return self._settings.GCS_TTS_BUCKET

    def tts_blob_path(
        self,
        text: str,
        *,
        voice_profile: str = "default",
        speaking_rate: float = 1.0,
        extension: str = "wav",
    ) -> str:
        """Return deterministic object path inside `gs://{GCS_TTS_BUCKET}`."""
        digest = compute_tts_sha256_key(
            text,
            voice_profile=voice_profile,
            speaking_rate=speaking_rate,
        )
        return f"tts/{digest}.{extension.lstrip('.')}"

    async def generate_structured(
        self,
        *,
        prompt: str,
        response_schema: type[SchemaT],
        tier: str = "fast",
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> SchemaT:
        """Execute an async structured JSON generation validated against Pydantic v2."""
        model_id = self.pro_model if tier == "pro" else self.fast_model
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )
        response = await self.client.aio.models.generate_content(
            model=model_id,
            contents=prompt,
            config=config,
        )
        if not response.text:
            raise RuntimeError("Empty structured response received from Gemini API.")
        return response_schema.model_validate_json(response.text)


def get_gemini_gateway() -> GeminiGateway:
    """Provide a GeminiGateway instance backed by active environment settings."""
    return GeminiGateway(get_settings())
