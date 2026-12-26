"""Unit tests for RBAC permissions matrix, mass-assignment defense, and ownership isolation."""

import uuid
from dataclasses import dataclass

import pytest
from app.api.schemas_auth import RegisterRequest
from app.auth.ownership import ensure_owner_or_admin, ensure_tenant_ownership
from app.auth.permissions import Permission, RoleName, has_permission, permissions_for_roles
from app.core.exceptions import NyvantaError
from pydantic import ValidationError


@dataclass
class _FakeActor:
    id: uuid.UUID
    tenant_id: uuid.UUID


def test_student_permissions_deny_admin_and_full_trace() -> None:
    roles = [RoleName.STUDENT.value]
    assert has_permission(roles, Permission.CORPUS_READ) is True
    assert has_permission(roles, Permission.OWN_RESOURCES_READ) is True
    assert has_permission(roles, Permission.TRACE_SUMMARY_READ) is True
    assert has_permission(roles, Permission.TRACE_FULL_READ) is False
    assert has_permission(roles, Permission.ADMIN_USERS_READ) is False
    assert has_permission(roles, Permission.ADMIN_ROLES_MANAGE) is False
    assert has_permission(roles, Permission.ADMIN_AUDIT_READ) is False


def test_faculty_permissions() -> None:
    roles = [RoleName.FACULTY.value]
    assert has_permission(roles, Permission.TRACE_FULL_READ) is True
    assert has_permission(roles, Permission.COHORT_TEMPLATE_MANAGE) is True
    assert has_permission(roles, Permission.COHORT_SUBMISSION_REVIEW) is True
    assert has_permission(roles, Permission.ADMIN_ROLES_MANAGE) is False


def test_researcher_permissions() -> None:
    roles = [RoleName.RESEARCHER.value]
    assert has_permission(roles, Permission.TRACE_FULL_READ) is True
    assert has_permission(roles, Permission.COHORT_TEMPLATE_MANAGE) is False
    assert has_permission(roles, Permission.ADMIN_USERS_READ) is False


def test_admin_permissions() -> None:
    roles = [RoleName.ADMIN.value]
    assert has_permission(roles, Permission.ADMIN_USERS_READ) is True
    assert has_permission(roles, Permission.ADMIN_ROLES_MANAGE) is True
    assert has_permission(roles, Permission.ADMIN_AUDIT_READ) is True
    assert has_permission(roles, Permission.ADMIN_CORPUS_INGEST) is True


def test_unknown_role_grants_zero_permissions() -> None:
    assert permissions_for_roles(["superadmin", "root"]) == set()


def test_register_schema_forbids_mass_assignment_of_roles() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            email="attacker@example.com",
            password="StrongLegalPassword!123",
            full_name="Attacker",
            roles=["admin"],  # type: ignore[call-arg]
        )


def test_cross_tenant_ownership_denies_with_404_or_403() -> None:
    uid_a = uuid.uuid4()
    uid_b = uuid.uuid4()
    actor_a = _FakeActor(id=uid_a, tenant_id=uid_a)

    # Same tenant succeeds
    ensure_tenant_ownership(actor=actor_a, resource_tenant_id=uid_a, resource_type="Case")

    # Cross tenant hides existence with 404 by default
    with pytest.raises(NyvantaError) as exc_404:
        ensure_tenant_ownership(actor=actor_a, resource_tenant_id=uid_b, resource_type="Case")
    assert exc_404.value.status_code == 404

    # Explicit 403 option
    with pytest.raises(NyvantaError) as exc_403:
        ensure_tenant_ownership(
            actor=actor_a,
            resource_tenant_id=uid_b,
            resource_type="Case",
            hide_existence=False,
        )
    assert exc_403.value.status_code == 403


def test_owner_or_admin_blocks_admin_unless_opted_in() -> None:
    uid_a = uuid.uuid4()
    uid_b = uuid.uuid4()
    admin = _FakeActor(id=uid_a, tenant_id=uid_a)

    with pytest.raises(NyvantaError) as exc_denied:
        ensure_owner_or_admin(
            actor=admin,
            actor_roles=["admin"],
            resource_tenant_id=uid_b,
            allow_admin=False,
        )
    assert exc_denied.value.status_code == 403

    ensure_owner_or_admin(
        actor=admin,
        actor_roles=["admin"],
        resource_tenant_id=uid_b,
        allow_admin=True,
    )
