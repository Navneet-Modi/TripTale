"""Argon2 password hashing, JWT token helpers, and signed media URLs."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def create_access_token(
    subject: str | UUID,
    extra_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": "access",
        "iat": now,
        "exp": expire,
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    subject: str | UUID,
    jti: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT refresh token with unique JTI."""
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(days=settings.refresh_token_expire_days))
    payload: dict[str, Any] = {
        "sub": str(subject),
        "jti": jti,
        "type": "refresh",
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT token."""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def _media_hmac_digest(media_id: UUID, variant_type: str, exp: int) -> str:
    settings = get_settings()
    msg = f"media:{media_id}:{variant_type}:{exp}".encode()
    return hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        msg,
        hashlib.sha256,
    ).hexdigest()


def _stable_exp_timestamp(ttl_seconds: int, bucket_seconds: int = 900) -> int:
    """Quantize expiry to 15-min windows so signed URLs remain identical across poll ticks."""
    now = int(datetime.now(UTC).timestamp())
    return ((now // bucket_seconds) + 1) * bucket_seconds + ttl_seconds


def build_signed_media_url(
    media_id: UUID,
    variant_type: str,
    ttl_seconds: int = 86400,
) -> str:
    """Build an HMAC-signed relative URL for browser <img> rendering and downloads."""
    settings = get_settings()
    exp = _stable_exp_timestamp(ttl_seconds)
    sig = _media_hmac_digest(media_id, variant_type, exp)
    query = urlencode({"exp": exp, "sig": sig})
    return f"{settings.api_v1_prefix}/media/{media_id}/variants/{variant_type}?{query}"


def build_signed_face_crop_url(
    face_id: UUID,
    ttl_seconds: int = 86400,
) -> str:
    """Build an HMAC-signed relative URL for browser face-avatar crop <img> rendering."""
    settings = get_settings()
    exp = _stable_exp_timestamp(ttl_seconds)
    sig = _media_hmac_digest(face_id, "face_crop", exp)
    query = urlencode({"exp": exp, "sig": sig})
    return f"{settings.api_v1_prefix}/media/faces/{face_id}/crop?{query}"


def build_signed_export_url(
    artifact_id: UUID,
    ttl_seconds: int = 86400,
) -> str:
    """Build an HMAC-signed relative URL for highlight PNG/PDF artifact downloads."""
    settings = get_settings()
    exp = _stable_exp_timestamp(ttl_seconds)
    sig = _media_hmac_digest(artifact_id, "highlight_export", exp)
    query = urlencode({"exp": exp, "sig": sig})
    return f"{settings.api_v1_prefix}/highlights/artifacts/{artifact_id}/download?{query}"


def verify_media_signature(media_id: UUID, variant_type: str, exp: int, sig: str) -> bool:
    """Verify an HMAC-signed media variant query signature and expiration."""
    now_ts = int(datetime.now(UTC).timestamp())
    if exp < now_ts:
        return False
    expected = _media_hmac_digest(media_id, variant_type, exp)
    return hmac.compare_digest(expected, sig)
