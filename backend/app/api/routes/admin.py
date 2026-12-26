"""Administrator endpoints under /api/v1/admin (RBAC-protected)."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_client_ip, get_request_id, require_permission
from app.api.schemas_auth import (
    AuditEventResponse,
    PaginatedAuditEventsResponse,
    PaginatedUsersResponse,
    UpdateRolesRequest,
    UserResponse,
)
from app.audit.service import list_audit_events
from app.auth.permissions import Permission
from app.auth.service import list_users, update_user_roles
from app.core.exceptions import NyvantaError
from app.infrastructure.database import get_db_session
from app.models.auth import User

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/users",
    response_model=PaginatedUsersResponse,
    summary="List registered users (admin only)",
)
async def admin_list_users(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_permission(Permission.ADMIN_USERS_READ)),
    db: AsyncSession = Depends(get_db_session),
) -> PaginatedUsersResponse:
    users, total = await list_users(db, limit=limit, offset=offset)
    return PaginatedUsersResponse(
        items=[UserResponse.from_model(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Fetch single user metadata (admin only)",
)
async def admin_get_user(
    user_id: uuid.UUID,
    _admin: User = Depends(require_permission(Permission.ADMIN_USERS_READ)),
    db: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise NyvantaError(
            code="NOT_FOUND",
            message="User not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return UserResponse.from_model(user)


@router.patch(
    "/users/{user_id}/roles",
    response_model=UserResponse,
    summary="Replace a user's assigned roles (admin only)",
)
async def admin_update_user_roles(
    user_id: uuid.UUID,
    payload: UpdateRolesRequest,
    request: Request,
    admin_user: User = Depends(require_permission(Permission.ADMIN_ROLES_MANAGE)),
    db: AsyncSession = Depends(get_db_session),
) -> UserResponse:
    updated = await update_user_roles(
        db,
        actor=admin_user,
        target_user_id=user_id,
        new_role_names=payload.roles,
        request_id=get_request_id(request),
        ip_address=get_client_ip(request),
    )
    return UserResponse.from_model(updated)


@router.get(
    "/audit-events",
    response_model=PaginatedAuditEventsResponse,
    summary="Query append-only audit log (admin only)",
)
async def admin_list_audit_events(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor_user_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None, max_length=100),
    outcome: Literal["success", "denied", "error"] | None = Query(default=None),
    from_ts: datetime | None = Query(default=None),
    to_ts: datetime | None = Query(default=None),
    _admin: User = Depends(require_permission(Permission.ADMIN_AUDIT_READ)),
    db: AsyncSession = Depends(get_db_session),
) -> PaginatedAuditEventsResponse:
    for label, ts in (("from_ts", from_ts), ("to_ts", to_ts)):
        if ts is not None and (ts.tzinfo is None or ts.utcoffset() is None):
            raise NyvantaError(
                code="VALIDATION_ERROR",
                message=f"Query parameter '{label}' must include an explicit timezone offset.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    items, total = await list_audit_events(
        db,
        limit=limit,
        offset=offset,
        actor_user_id=actor_user_id,
        action=action,
        outcome=outcome,
        from_ts=from_ts,
        to_ts=to_ts,
    )
    return PaginatedAuditEventsResponse(
        items=[AuditEventResponse.from_model(e) for e in items],
        total=total,
        limit=limit,
        offset=offset,
    )
