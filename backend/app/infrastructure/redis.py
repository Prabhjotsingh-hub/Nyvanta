"""Async Redis client lifecycle and health probe."""

import asyncio

from redis.asyncio import Redis

from app.core.config import Settings, get_settings

_redis_client: Redis | None = None


def init_redis(settings: Settings | None = None) -> None:
    """Initialize shared async Redis client."""
    global _redis_client
    cfg = settings or get_settings()
    _redis_client = Redis.from_url(
        cfg.redis_url,
        decode_responses=True,
        socket_connect_timeout=cfg.readiness_check_timeout_seconds,
        socket_timeout=cfg.readiness_check_timeout_seconds,
    )


def get_redis_client() -> Redis:
    """Return initialized async Redis client."""
    if _redis_client is None:
        init_redis()
    assert _redis_client is not None
    return _redis_client


async def close_redis() -> None:
    """Close shared Redis connection pool cleanly."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
    _redis_client = None


async def check_redis_health(timeout_seconds: float = 2.0) -> tuple[bool, str | None]:
    """Verify Redis connectivity with a bounded PING probe."""
    try:
        async with asyncio.timeout(timeout_seconds):
            client = get_redis_client()
            pong = await client.ping()
            return (True, None) if pong else (False, "ping_failed")
    except TimeoutError:
        return False, "timeout"
    except Exception:
        return False, "connection_failed"
