"""Production API Budget Guardian: Sliding-Window Rate Limiter & Orphan Live Session Guard.

Protects Cloud Run & Gemini API spend:
1. Sliding-window rate limiting on `/auth`, `/writing/evaluate`, and `/tts`.
2. `LiveSessionBudgetGuard`: automatically cuts any `/api/v1/live/ws` WebSocket after:
   - `LIVE_SILENCE_TIMEOUT_SECONDS` (default 90s) of acoustic silence / inactivity, OR
   - `MAX_LIVE_MINUTES_PER_SESSION` (default 15m) of continuous live block duration.
"""

from collections import defaultdict, deque
import math
import struct
import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings

# RMS threshold distinguishing real human speech from silent background AudioWorklet frames
PCM16_SPEECH_RMS_FLOOR: float = 0.012


def compute_pcm16_rms(pcm_bytes: bytes) -> float:
    """Compute normalized [0.0..1.0] RMS energy of 16-bit signed little-endian mono PCM."""
    sample_count = len(pcm_bytes) // 2
    if sample_count <= 0:
        return 0.0
    # Sample up to 240 frames evenly for sub-microsecond overhead
    stride = max(1, sample_count // 240)
    total_sq = 0.0
    counted = 0
    for idx in range(0, sample_count * 2 - 1, stride * 2):
        (sample,) = struct.unpack_from("<h", pcm_bytes, idx)
        norm = sample / 32768.0
        total_sq += norm * norm
        counted += 1
    return math.sqrt(total_sq / max(1, counted))


class SlidingWindowRateLimiter:
    """Lightweight per-key sliding-window rate limiter (zero external Redis dependency)."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(
        self,
        key: str,
        *,
        max_requests: int,
        window_seconds: float = 60.0,
        now: float | None = None,
    ) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)`."""
        current = now if now is not None else time.monotonic()
        cutoff = current - window_seconds
        bucket = self._buckets[key]

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max_requests:
            retry_after = max(1, int(math.ceil(bucket[0] + window_seconds - current)))
            return False, retry_after

        bucket.append(current)
        return True, 0

    def reset(self) -> None:
        self._buckets.clear()


class LiveSessionBudgetGuard:
    """Tracks acoustic activity and continuous session budget for `/api/v1/live/ws`."""

    def __init__(
        self,
        *,
        silence_timeout_seconds: float = 90.0,
        max_session_minutes: float = 15.0,
        now: float | None = None,
    ) -> None:
        started = now if now is not None else time.monotonic()
        self.started_at: float = started
        self.last_vocal_activity_at: float = started
        self.silence_timeout_seconds: float = float(silence_timeout_seconds)
        self.max_session_seconds: float = float(max_session_minutes) * 60.0

    def record_meaningful_activity(self, *, now: float | None = None) -> None:
        """Reset silence timer upon speech or interactive turn."""
        self.last_vocal_activity_at = now if now is not None else time.monotonic()

    def record_pcm_chunk(self, pcm_bytes: bytes, *, now: float | None = None) -> bool:
        """Inspect PCM16 frame energy; only reset silence timer if voice exceeds floor."""
        if compute_pcm16_rms(pcm_bytes) >= PCM16_SPEECH_RMS_FLOOR:
            self.record_meaningful_activity(now=now)
            return True
        return False

    def check_violation(self, *, now: float | None = None) -> str | None:
        """Return `'max_duration_exceeded'` or `'silence_timeout'` if budget is breached."""
        current = now if now is not None else time.monotonic()
        if (current - self.started_at) >= self.max_session_seconds:
            return "max_duration_exceeded"
        if (current - self.last_vocal_activity_at) >= self.silence_timeout_seconds:
            return "silence_timeout"
        return None


rate_limiter = SlidingWindowRateLimiter()


def _client_identity(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_limit(scope: str, identity: str, max_per_min: int) -> None:
    allowed, retry_after = rate_limiter.check_and_record(
        f"{scope}:{identity}",
        max_requests=max_per_min,
        window_seconds=60.0,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {scope}. Please retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


async def rate_limit_auth(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    _enforce_limit("auth", _client_identity(request), settings.RATE_LIMIT_AUTH_PER_MIN)


async def rate_limit_writing(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    auth_hdr = request.headers.get("authorization", "")
    key = auth_hdr[-24:] if auth_hdr else _client_identity(request)
    _enforce_limit("writing", key, settings.RATE_LIMIT_WRITING_PER_MIN)


async def rate_limit_tts(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    _enforce_limit("tts", _client_identity(request), settings.RATE_LIMIT_TTS_PER_MIN)
