"""Shared Pydantic v2 response schemas for Phase 1 API."""

from typing import Literal

from pydantic import BaseModel, Field


class DependencyCheck(BaseModel):
    """Health result for a single infrastructure dependency (no secrets exposed)."""

    status: Literal["ok", "error"]
    detail: str | None = Field(
        default=None,
        description="Sanitized diagnostic code when status is 'error'.",
    )


class LivenessResponse(BaseModel):
    """Response schema for GET /health/live."""

    status: Literal["alive"] = "alive"
    service: str
    version: str


class ReadinessResponse(BaseModel):
    """Response schema for GET /health/ready."""

    status: Literal["ready", "not_ready"]
    checks: dict[str, DependencyCheck]


class SystemInfoResponse(BaseModel):
    """Public metadata for GET /api/v1/system/info."""

    name: str
    version: str
    environment: str
    api_prefix: str
    educational_disclaimer: str
