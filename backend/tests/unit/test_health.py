"""Unit tests for liveness, readiness, system info, and error envelope."""

from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


async def test_liveness_succeeds_without_dependencies(async_client: AsyncClient) -> None:
    resp = await async_client.get("/health/live")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "alive"
    assert body["service"] == "NYVANTA"
    assert "X-Request-ID" in resp.headers


async def test_readiness_returns_200_when_all_healthy(async_client: AsyncClient) -> None:
    with (
        patch(
            "app.api.routes.health.check_postgres_health",
            new=AsyncMock(return_value=(True, None)),
        ),
        patch(
            "app.api.routes.health.check_redis_health",
            new=AsyncMock(return_value=(True, None)),
        ),
    ):
        resp = await async_client.get("/health/ready")

    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "status": "ready",
        "checks": {
            "postgres": {"status": "ok", "detail": None},
            "redis": {"status": "ok", "detail": None},
        },
    }


async def test_readiness_returns_503_when_dependency_fails(async_client: AsyncClient) -> None:
    with (
        patch(
            "app.api.routes.health.check_postgres_health",
            new=AsyncMock(return_value=(False, "connection_failed")),
        ),
        patch("app.api.routes.health.check_redis_health", new=AsyncMock(return_value=(True, None))),
    ):
        resp = await async_client.get("/health/ready")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["postgres"]["status"] == "error"
    assert body["checks"]["redis"]["status"] == "ok"


async def test_system_info_returns_metadata_and_disclaimer(async_client: AsyncClient) -> None:
    resp = await async_client.get("/api/v1/system/info")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "NYVANTA"
    assert body["api_prefix"] == "/api/v1"
    assert "educational" in body["educational_disclaimer"].lower()


async def test_not_found_uses_standard_error_envelope(async_client: AsyncClient) -> None:
    resp = await async_client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "NOT_FOUND"
    assert {"code", "message", "details", "request_id", "timestamp"}.issubset(body.keys())
