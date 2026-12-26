"""Centralized FastAPI dependencies for authentication and RBAC enforcement."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_event
from app.auth.permissions import Permission, has_permission
from app.auth.security import TokenValidationError, decode_access_token
from app.core.config import Settings, get_settings
from app.core.exceptions import NyvantaError
from app.infrastructure.database import get_db_session
from app.models.auth import User

_bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str | None:
    """Return direct client IP (avoid blindly trusting spoofable X-Forwarded-For)."""
    return request.client.host if request.client else None


def get_request_id(request: Request) -> str:
    """Return correlation ID set by request_context_middleware."""
    return str(getattr(request.state, "request_id", "unknown"))


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    """Authenticate Bearer JWT, verify claims, active flag, and token_version."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Authentication required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        claims = decode_access_token(credentials.credentials, settings)
    except TokenValidationError as exc:
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired access token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user = (await db.execute(select(User).where(User.id == claims.user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired access token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user.token_version != claims.token_version:
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Session has been invalidated. Please sign in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    request.state.user_id = str(user.id)
    return user


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User | None:
    """Best-effort user resolution for logout audit attribution without failing."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        return None
    try:
        claims = decode_access_token(credentials.credentials, settings)
    except TokenValidationError:
        return None
    user = (await db.execute(select(User).where(User.id == claims.user_id))).scalar_one_or_none()
    if user is None or not user.is_active or user.token_version != claims.token_version:
        return None
    return user


def require_permission(
    required: Permission,
) -> Callable[..., Coroutine[Any, Any, User]]:
    """Dependency factory enforcing server-side deny-by-default RBAC permissions."""

    async def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db_session),
    ) -> User:
        if not has_permission(current_user.role_names, required):
            await record_audit_event(
                db,
                action="access.denied",
                resource_type="endpoint",
                resource_id=request.url.path[:128],
                actor_user_id=current_user.id,
                tenant_id=current_user.tenant_id,
                outcome="denied",
                request_id=get_request_id(request),
                ip_address=get_client_ip(request),
                details={"required_permission": required.value, "method": request.method},
            )
            await db.commit()
            raise NyvantaError(
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _dependency
