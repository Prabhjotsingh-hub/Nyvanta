"""Authenticated user profile endpoints under /api/v1/users."""

from fastapi import APIRouter, Depends

from app.api.dependencies.auth import get_current_user
from app.api.schemas_auth import UserResponse
from app.models.auth import User

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse, summary="Return authenticated user profile")
async def read_current_user(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Return profile, tenant_id, roles, and resolved permissions for the caller."""
    return UserResponse.from_model(current_user)
