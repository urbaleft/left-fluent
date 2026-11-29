"""Password hashing (Argon2id/Bcrypt via pwdlib) and JWT authentication utilities."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import Settings, get_settings

password_hasher = PasswordHash.recommended()


class TokenVerificationError(Exception):
    """Raised when a JWT access token is expired, malformed, or invalid."""


def hash_password(plain_password: str) -> str:
    """Hash a user plaintext password using Argon2id."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored cryptographic hash."""
    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    subject: str | UUID,
    *,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Issue a signed JWT access token for a given user ID."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=cfg.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "left-fluent-api",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, cfg.JWT_SECRET, algorithm=cfg.JWT_ALGORITHM)


def decode_access_token(
    token: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Validate and decode a JWT access token."""
    cfg = settings or get_settings()
    try:
        decoded: dict[str, Any] = jwt.decode(
            token,
            cfg.JWT_SECRET,
            algorithms=[cfg.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
        return decoded
    except InvalidTokenError as exc:
        raise TokenVerificationError("Invalid or expired authentication token.") from exc
