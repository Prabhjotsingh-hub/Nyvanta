"""Redis-backed fixed-window rate limiter for authentication endpoints."""

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import NyvantaError
from app.core.logging import get_logger
from app.infrastructure.redis import get_redis_client

logger = get_logger(__name__)


async def enforce_rate_limit(
    *,
    bucket: str,
    identifier: str,
    limit: int,
    window_seconds: int,
    settings: Settings,
) -> None:
    """Increment Redis counter for (bucket, identifier) and raise 429 if exceeded.

    Fails closed (503) if Redis is unavailable while rate limiting is enabled,
    so brute-force protection cannot be bypassed silently.
    """
    if not settings.auth_rate_limit_enabled:
        return

    key = f"rl:{bucket}:{identifier}"
    try:
        client = get_redis_client()
        count = int(await client.incr(key))
        if count == 1:
            await client.expire(key, window_seconds)
        ttl = int(await client.ttl(key))
        if ttl < 0:
            await client.expire(key, window_seconds)
            ttl = window_seconds
    except Exception as exc:
        logger.error("rate_limit_backend_error", bucket=bucket, exc_info=exc)
        raise NyvantaError(
            code="SERVICE_UNAVAILABLE",
            message="Rate-limiting service is temporarily unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    if count > limit:
        raise NyvantaError(
            code="RATE_LIMITED",
            message="Too many requests. Please try again later.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": max(ttl, 1)},
        )


async def check_failed_login_lockout(
    *,
    email: str,
    max_failures: int = 5,
    window_seconds: int = 900,
    settings: Settings,
) -> None:
    """Reject login attempts temporarily after repeated failures for an email."""
    if not settings.auth_rate_limit_enabled:
        return

    key = f"auth_fail:{email}"
    try:
        client = get_redis_client()
        raw = await client.get(key)
        failures = int(raw) if raw is not None else 0
        if failures >= max_failures:
            ttl = max(int(await client.ttl(key)), 1)
            raise NyvantaError(
                code="RATE_LIMITED",
                message="Too many failed login attempts. Please try again later.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                details={"retry_after_seconds": ttl},
            )
    except NyvantaError:
        raise
    except Exception as exc:
        logger.error("login_lockout_backend_error", exc_info=exc)
        raise NyvantaError(
            code="SERVICE_UNAVAILABLE",
            message="Authentication protection service is temporarily unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc


async def record_failed_login_attempt(
    *,
    email: str,
    window_seconds: int = 900,
    settings: Settings,
) -> None:
    """Increment per-account failed login counter in Redis."""
    if not settings.auth_rate_limit_enabled:
        return

    key = f"auth_fail:{email}"
    try:
        client = get_redis_client()
        count = int(await client.incr(key))
        if count == 1:
            await client.expire(key, window_seconds)
        ttl = int(await client.ttl(key))
        if ttl < 0:
            await client.expire(key, window_seconds)
    except Exception as exc:
        logger.warning("login_failure_record_error", exc_info=exc)


async def clear_failed_login_attempts(*, email: str, settings: Settings) -> None:
    """Clear per-account failed login counter after successful authentication."""
    if not settings.auth_rate_limit_enabled:
        return

    try:
        client = get_redis_client()
        await client.delete(f"auth_fail:{email}")
    except Exception as exc:
        logger.warning("login_failure_clear_error", exc_info=exc)
