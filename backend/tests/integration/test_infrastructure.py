"""Integration tests verifying live PostgreSQL/pgvector, Redis, and Celery.

Run with: pytest -m integration
"""

import pytest
from app.core.config import get_settings
from app.infrastructure.database import check_postgres_health, dispose_db, init_db
from app.infrastructure.redis import check_redis_health, close_redis, init_redis
from app.infrastructure.tasks.smoke import smoke_ping


@pytest.mark.integration
async def test_postgres_and_pgvector_connectivity() -> None:
    settings = get_settings()
    init_db(settings)
    try:
        ok, detail = await check_postgres_health(timeout_seconds=5.0)
        assert ok is True, f"PostgreSQL/pgvector check failed: {detail}"
    finally:
        await dispose_db()


@pytest.mark.integration
async def test_redis_connectivity() -> None:
    settings = get_settings()
    init_redis(settings)
    try:
        ok, detail = await check_redis_health(timeout_seconds=5.0)
        assert ok is True, f"Redis check failed: {detail}"
    finally:
        await close_redis()


@pytest.mark.integration
def test_celery_smoke_task_roundtrip() -> None:
    async_result = smoke_ping.delay("integration-ping")
    result = async_result.get(timeout=15)
    assert result["status"] == "ok"
    assert result["echo"] == "integration-ping"
