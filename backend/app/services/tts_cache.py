"""SHA-256 Permanent TTS Audio Cache Service (`GCS_TTS_BUCKET` + `/tmp/tts_cache` fallback).

Lookup hierarchy:
1. Local fast disk cache (`/tmp/tts_cache/{sha256}.wav`).
2. Google Cloud Storage (`gs://{GCS_TTS_BUCKET}/tts/{sha256}.wav`) when GCP credentials exist.
3. On cache miss: invokes official `google-genai` SDK using `settings.GEMINI_TTS_MODEL`
   (never hardcoded), wraps PCM in RIFF WAV if needed, and persists permanently.
"""

import asyncio
import io
import math
from pathlib import Path
import struct
from typing import Any
import wave

from google import genai
from google.genai import types

from app.ai.client import compute_tts_sha256_key
from app.core.config import Settings, get_settings

DEFAULT_LOCAL_CACHE_DIR = Path("/tmp/tts_cache")


def wrap_pcm16_as_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Return valid RIFF WAV bytes (pass-through if already RIFF WAV)."""
    if pcm_bytes.startswith(b"RIFF") and b"WAVE" in pcm_bytes[:16]:
        return pcm_bytes

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_bytes)
    return buf.getvalue()


def _generate_dev_cue_wav(duration_sec: float = 0.35, sample_rate: int = 16000) -> bytes:
    """Synthesize a clean, soft acoustic cue WAV only when dev placeholder API keys are used."""
    num_samples = int(duration_sec * sample_rate)
    frames = bytearray()
    for i in range(num_samples):
        t = i / sample_rate
        envelope = math.sin(math.pi * (i / num_samples))
        sample = 0.18 * envelope * math.sin(2.0 * math.pi * 523.25 * t)
        frames.extend(struct.pack("<h", int(sample * 32767)))
    return wrap_pcm16_as_wav(bytes(frames), sample_rate=sample_rate)


class TTSCacheService:
    """Deterministic SHA-256 TTS audio cache backed by GCS + local `/tmp/tts_cache`."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        local_cache_dir: Path = DEFAULT_LOCAL_CACHE_DIR,
    ) -> None:
        self._settings = settings or get_settings()
        self._local_dir = local_cache_dir
        self._local_dir.mkdir(parents=True, exist_ok=True)
        self._gcs_checked = False
        self._gcs_bucket: Any = None

    @staticmethod
    def hash_text(
        text: str,
        *,
        voice_config: str = "default",
        speaking_rate: float = 1.0,
    ) -> str:
        return compute_tts_sha256_key(
            text,
            voice_profile=voice_config,
            speaking_rate=speaking_rate,
        )

    def _get_gcs_bucket(self) -> Any:
        """Lazily attach to Google Cloud Storage bucket if credentials are available."""
        if self._gcs_checked:
            return self._gcs_bucket
        self._gcs_checked = True

        if self._settings.ENVIRONMENT == "test":
            return None

        import os

        if not (
            os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
            or os.environ.get("K_SERVICE")
            or os.environ.get("GOOGLE_CLOUD_PROJECT")
        ):
            return None

        try:
            from google.cloud import storage  # type: ignore[import-untyped]

            client = storage.Client()
            self._gcs_bucket = client.bucket(self._settings.GCS_TTS_BUCKET)
        except Exception:
            self._gcs_bucket = None
        return self._gcs_bucket

    def _local_path(self, sha256_hash: str) -> Path:
        return self._local_dir / f"{sha256_hash}.wav"

    async def _read_from_gcs(self, sha256_hash: str) -> bytes | None:
        bucket = self._get_gcs_bucket()
        if bucket is None:
            return None

        def _download() -> bytes | None:
            blob = bucket.blob(f"tts/{sha256_hash}.wav")
            if not blob.exists():
                return None
            return bytes(blob.download_as_bytes())

        try:
            return await asyncio.to_thread(_download)
        except Exception:
            return None

    async def _write_to_gcs(self, sha256_hash: str, wav_bytes: bytes) -> None:
        bucket = self._get_gcs_bucket()
        if bucket is None:
            return

        def _upload() -> None:
            blob = bucket.blob(f"tts/{sha256_hash}.wav")
            blob.cache_control = "public, max-age=31536000, immutable"
            blob.upload_from_string(wav_bytes, content_type="audio/wav")

        try:
            await asyncio.to_thread(_upload)
        except Exception:
            # Local cache still preserves availability in dev/disconnected environments
            pass

    async def _synthesize_via_gemini(self, text: str) -> bytes:
        """Invoke `google-genai` strictly using `settings.GEMINI_TTS_MODEL`."""
        api_key = self._settings.GEMINI_API_KEY
        if self._settings.ENVIRONMENT in ("development", "test") and (
            api_key.startswith("REPLACE_WITH") or api_key.startswith("test-only")
        ):
            return _generate_dev_cue_wav()

        from app.ai.client import build_genai_client

        client = build_genai_client(api_key)
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
        )
        response = await client.aio.models.generate_content(
            model=self._settings.GEMINI_TTS_MODEL,
            contents=text,
            config=config,
        )

        # Extract inline audio bytes from Gemini response candidates
        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            parts = getattr(content, "parts", None) or []
            for part in parts:
                inline_data = getattr(part, "inline_data", None)
                raw_bytes = getattr(inline_data, "data", None)
                if isinstance(raw_bytes, (bytes, bytearray)) and len(raw_bytes) > 0:
                    return wrap_pcm16_as_wav(bytes(raw_bytes))

        raise RuntimeError("Gemini TTS model returned no audio bytes.")

    async def get_or_create_audio(
        self,
        *,
        sha256_hash: str,
        tts_text: str | None = None,
    ) -> tuple[bytes, str]:
        """Return `(wav_bytes, source)` checking local cache -> GCS -> Gemini TTS synthesis."""
        local_file = self._local_path(sha256_hash)
        if local_file.exists():
            return local_file.read_bytes(), "local_cache"

        gcs_bytes = await self._read_from_gcs(sha256_hash)
        if gcs_bytes is not None:
            local_file.write_bytes(gcs_bytes)
            return gcs_bytes, "gcs_cache"

        if not tts_text:
            raise KeyError(f"Audio hash {sha256_hash} not cached and no tts_text provided.")

        wav_bytes = await self._synthesize_via_gemini(tts_text)
        local_file.write_bytes(wav_bytes)
        await self._write_to_gcs(sha256_hash, wav_bytes)
        return wav_bytes, "synthesized"
