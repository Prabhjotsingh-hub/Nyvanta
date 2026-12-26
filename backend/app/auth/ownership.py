"""Reusable single-user tenant and resource ownership enforcement helpers.

Designed for reuse by Phase 3+ domain services (cases, documents, facts,
evidence, simulations, and retrieval ACL predicates).
"""

import uuid
from typing import Protocol

from fastapi import status

from app.core.exceptions import NyvantaError


class OwnedResource(Protocol):
    """Protocol satisfied by any tenant-scoped ORM entity."""

    tenant_id: uuid.UUID


class ActingUser(Protocol):
    """Minimal authenticated actor interface required for ownership checks."""

    id: uuid.UUID
    tenant_id: uuid.UUID


def is_same_tenant(actor: ActingUser, resource_tenant_id: uuid.UUID) -> bool:
    """Return True iff the resource belongs to the actor's tenant workspace."""
    return actor.tenant_id == resource_tenant_id


def ensure_tenant_ownership(
    *,
    actor: ActingUser,
    resource_tenant_id: uuid.UUID,
    resource_type: str,
    hide_existence: bool = True,
) -> None:
    """Deny cross-tenant access (404 by default to prevent IDOR enumeration, or 403)."""
    if not is_same_tenant(actor, resource_tenant_id):
        if hide_existence:
            raise NyvantaError(
                code="NOT_FOUND",
                message=f"{resource_type} not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        raise NyvantaError(
            code="FORBIDDEN",
            message="You do not have permission to access this resource.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def ensure_owner_or_admin(
    *,
    actor: ActingUser,
    actor_roles: list[str],
    resource_tenant_id: uuid.UUID,
    allow_admin: bool = False,
) -> None:
    """Enforce ownership (with explicit opt-in for admin metadata operations only)."""
    if is_same_tenant(actor, resource_tenant_id):
        return
    if allow_admin and "admin" in actor_roles:
        return
    raise NyvantaError(
        code="FORBIDDEN",
        message="Access to this resource is forbidden.",
        status_code=status.HTTP_403_FORBIDDEN,
    )
