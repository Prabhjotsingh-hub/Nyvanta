"""Versioned system metadata route under /api/v1."""

from fastapi import APIRouter, Depends

from app.api.schemas import SystemInfoResponse
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/system", tags=["system"])

EDUCATIONAL_DISCLAIMER = (
    "NYVANTA is an educational, research, and experimentation platform. "
    "It does not provide legal advice or replace qualified legal professionals."
)


@router.get("/info", response_model=SystemInfoResponse, summary="Public platform metadata")
async def system_info(settings: Settings = Depends(get_settings)) -> SystemInfoResponse:
    """Return non-sensitive platform version and positioning metadata."""
    return SystemInfoResponse(
        name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        api_prefix=settings.api_v1_prefix,
        educational_disclaimer=EDUCATIONAL_DISCLAIMER,
    )
