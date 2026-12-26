"""Cryptographic primitives for password hashing, JWT access tokens, and opaque tokens."""

import asyncio
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from app.core.config import Settings

# RFC 9106-aligned Argon2id defaults (argon2-cffi uses Type.ID by default)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Precomputed dummy hash to equalize timing when login email does not exist
_DUMMY_PASSWORD_HASH: str = _password_hasher.hash("nyvanta-dummy-timing-equalization-value")

# Bound concurrent Argon2id executions to protect memory & CPU on the API process
_ARGON2_SEMAPHORE = asyncio.Semaphore(4)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


async def hash_password_async(plain_password: str) -> str:
    """Offload CPU/memory-heavy Argon2id hashing off the asyncio event loop."""
    async with _ARGON2_SEMAPHORE:
        return await asyncio.to_thread(hash_password, plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


async def verify_password_async(plain_password: str, password_hash: str) -> bool:
    """Offload Argon2id verification off the asyncio event loop."""
    async with _ARGON2_SEMAPHORE:
        return await asyncio.to_thread(verify_password, plain_password, password_hash)


def verify_dummy_password(plain_password: str) -> None:
    """Run Argon2id verification against a dummy hash to mitigate user enumeration timing."""
    verify_password(plain_password, _DUMMY_PASSWORD_HASH)


async def verify_dummy_password_async(plain_password: str) -> None:
    """Offload dummy Argon2id verification off the asyncio event loop."""
    async with _ARGON2_SEMAPHORE:
        await asyncio.to_thread(verify_dummy_password, plain_password)


def password_needs_rehash(password_hash: str) -> bool:
    """Check whether a stored hash should be upgraded to current Argon2id parameters."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def generate_opaque_token(num_bytes: int = 48) -> str:
    """Generate a high-entropy URL-safe CSPRNG opaque token (default 384 bits)."""
    return secrets.token_urlsafe(num_bytes)


def hash_opaque_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate a URL-safe CSRF double-submit token."""
    return secrets.token_urlsafe(32)


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two secrets safely in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated claims extracted from a signed NYVANTA access JWT."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    roles: list[str]
    token_version: int
    jti: str
    expires_at: datetime


class TokenValidationError(Exception):
    """Raised when a JWT fails signature, claim, or expiration verification."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _require_jwt_secret(settings: Settings) -> str:
    if not settings.jwt_secret_key or len(settings.jwt_secret_key) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must be configured with at least 32 characters before issuing tokens."
        )
    return settings.jwt_secret_key


def create_access_token(
    *,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    roles: list[str],
    token_version: int,
    settings: Settings,
) -> tuple[str, int]:
    """Create a signed, short-lived HS256 JWT access token. Returns (token, expires_in_sec)."""
    secret = _require_jwt_secret(settings)
    now = datetime.now(UTC)
    expires_in = settings.jwt_access_token_expire_minutes * 60
    expires_at = now + timedelta(seconds=expires_in)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "roles": list(roles),
        "token_version": token_version,
        "type": "access",
        "jti": uuid.uuid4().hex,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)
    return encoded, expires_in


def decode_access_token(token: str, settings: Settings) -> AccessTokenClaims:
    """Strictly verify signature, algorithm, issuer, audience, expiry, and claim types."""
    secret = _require_jwt_secret(settings)
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["sub", "tenant_id", "roles", "token_version", "jti", "exp", "iat"]
            },
        )
    except ExpiredSignatureError as exc:
        raise TokenValidationError("token_expired") from exc
    except InvalidTokenError as exc:
        raise TokenValidationError("token_invalid") from exc

    if payload.get("type") != "access":
        raise TokenValidationError("invalid_token_type")

    try:
        user_id = uuid.UUID(str(payload["sub"]))
        tenant_id = uuid.UUID(str(payload["tenant_id"]))
        raw_tv = payload["token_version"]
        if not isinstance(raw_tv, int) or isinstance(raw_tv, bool) or raw_tv < 1:
            raise TokenValidationError("invalid_token_version")
        token_version = raw_tv
        roles_raw = payload["roles"]
        if not isinstance(roles_raw, list) or not all(isinstance(r, str) for r in roles_raw):
            raise TokenValidationError("invalid_roles_claim")
        raw_jti = payload["jti"]
        if not isinstance(raw_jti, str) or not raw_jti.strip():
            raise TokenValidationError("invalid_jti_claim")
        jti = raw_jti
        expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    except (KeyError, ValueError, TypeError) as exc:
        raise TokenValidationError("malformed_claims") from exc

    return AccessTokenClaims(
        user_id=user_id,
        tenant_id=tenant_id,
        roles=list(roles_raw),
        token_version=token_version,
        jti=jti,
        expires_at=expires_at,
    )
