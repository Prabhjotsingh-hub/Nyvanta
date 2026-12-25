"""Liveness and readiness probe endpoints (unversioned)."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.schemas import DependencyCheck, LivenessResponse, ReadinessResponse
from app.core.config import Settings, get_settings
from app.infrastructure.database import check_postgres_health
from app.infrastructure.redis import check_redis_health

router = APIRouter(tags=["health"])


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process liveness probe",
)
async def liveness(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    """Confirm the API process is alive without touching external dependencies."""
    return LivenessResponse(
        status="alive",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"model": ReadinessResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
    summary="Infrastructure readiness probe",
)
async def readiness(settings: Settings = Depends(get_settings)) -> JSONResponse:
    """Verify PostgreSQL (with pgvector) and Redis connectivity."""
    timeout = settings.readiness_check_timeout_seconds

    pg_ok, pg_detail = await check_postgres_health(timeout_seconds=timeout)
    redis_ok, redis_detail = await check_redis_health(timeout_seconds=timeout)

    checks = {
        "postgres": DependencyCheck(status="ok" if pg_ok else "error", detail=pg_detail),
        "redis": DependencyCheck(status="ok" if redis_ok else "error", detail=redis_detail),
    }

    all_ready = pg_ok and redis_ok
    payload = ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        checks=checks,
    )
    http_status = status.HTTP_200_OK if all_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload.model_dump())
