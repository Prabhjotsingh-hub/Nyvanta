"""Pydantic v2 request and response schemas for Auth, Users, and Admin endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.auth.permissions import RoleName, permissions_for_roles
from app.models.audit import AuditEvent
from app.models.auth import User


class RegisterRequest(BaseModel):
    """Public registration payload (`extra='forbid'` blocks mass assignment of roles)."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)

    @field_validator("full_name")
    @classmethod
    def validate_full_name_nonblank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Full name must not be blank.")
        return stripped

    @field_validator("password")
    @classmethod
    def validate_password_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password must not be blank or whitespace only.")
        return value


class LoginRequest(BaseModel):
    """Credential sign-in payload."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    """Authenticated password-change payload."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("New password must not be blank or whitespace only.")
        return value


class UpdateRolesRequest(BaseModel):
    """Admin role-replacement payload."""

    model_config = ConfigDict(extra="forbid")

    roles: list[RoleName] = Field(min_length=1, max_length=4)


class UserResponse(BaseModel):
    """Safe user profile projection (never exposes password_hash or token_version)."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    tenant_id: uuid.UUID
    roles: list[str]
    permissions: list[str]
    created_at: datetime

    @classmethod
    def from_model(cls, user: User) -> "UserResponse":
        roles = user.role_names
        perms = sorted(p.value for p in permissions_for_roles(roles))
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            tenant_id=user.tenant_id,
            roles=roles,
            permissions=perms,
            created_at=user.created_at,
        )


class AuthTokenResponse(BaseModel):
    """Response carrying short-lived access JWT and user summary."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse


class MessageResponse(BaseModel):
    """Simple confirmation payload."""

    message: str


class PaginatedUsersResponse(BaseModel):
    """Offset-paginated user listing for admins."""

    items: list[UserResponse]
    total: int
    limit: int
    offset: int


class AuditEventResponse(BaseModel):
    """Immutable audit record projection."""

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    tenant_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    request_id: str
    outcome: str
    details: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_model(cls, event: AuditEvent) -> "AuditEventResponse":
        return cls(
            id=event.id,
            actor_user_id=event.actor_user_id,
            tenant_id=event.tenant_id,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            ip_address=str(event.ip_address) if event.ip_address is not None else None,
            request_id=event.request_id,
            outcome=event.outcome,
            details=event.details,
            created_at=event.created_at,
        )


class PaginatedAuditEventsResponse(BaseModel):
    """Offset-paginated audit event listing for admins."""

    items: list[AuditEventResponse]
    total: int
    limit: int
    offset: int
