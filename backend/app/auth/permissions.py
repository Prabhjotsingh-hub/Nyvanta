"""Centralized RBAC role definitions and explicit permissions matrix."""

from collections.abc import Iterable
from enum import StrEnum


class RoleName(StrEnum):
    """Canonical NYVANTA roles aligned with USER_PERSONAS.md."""

    STUDENT = "student"
    FACULTY = "faculty"
    RESEARCHER = "researcher"
    ADMIN = "admin"


class Permission(StrEnum):
    """Explicit fine-grained permissions enforced server-side."""

    CORPUS_READ = "corpus:read"
    OWN_RESOURCES_READ = "own_resources:read"
    OWN_RESOURCES_WRITE = "own_resources:write"
    OWN_RESOURCES_DELETE = "own_resources:delete"
    TRACE_SUMMARY_READ = "trace:summary:read"
    TRACE_FULL_READ = "trace:full:read"
    COHORT_TEMPLATE_MANAGE = "cohort:template:manage"
    COHORT_SUBMISSION_REVIEW = "cohort:submission:review"
    ADMIN_USERS_READ = "admin:users:read"
    ADMIN_ROLES_MANAGE = "admin:roles:manage"
    ADMIN_AUDIT_READ = "admin:audit:read"
    ADMIN_EVALUATIONS_READ = "admin:evaluations:read"
    ADMIN_CORPUS_INGEST = "admin:corpus:ingest"
    ADMIN_METRICS_READ = "admin:metrics:read"


ROLE_PERMISSIONS: dict[RoleName, frozenset[Permission]] = {
    RoleName.STUDENT: frozenset(
        {
            Permission.CORPUS_READ,
            Permission.OWN_RESOURCES_READ,
            Permission.OWN_RESOURCES_WRITE,
            Permission.OWN_RESOURCES_DELETE,
            Permission.TRACE_SUMMARY_READ,
        }
    ),
    RoleName.FACULTY: frozenset(
        {
            Permission.CORPUS_READ,
            Permission.OWN_RESOURCES_READ,
            Permission.OWN_RESOURCES_WRITE,
            Permission.OWN_RESOURCES_DELETE,
            Permission.TRACE_SUMMARY_READ,
            Permission.TRACE_FULL_READ,
            Permission.COHORT_TEMPLATE_MANAGE,
            Permission.COHORT_SUBMISSION_REVIEW,
        }
    ),
    RoleName.RESEARCHER: frozenset(
        {
            Permission.CORPUS_READ,
            Permission.OWN_RESOURCES_READ,
            Permission.OWN_RESOURCES_WRITE,
            Permission.OWN_RESOURCES_DELETE,
            Permission.TRACE_SUMMARY_READ,
            Permission.TRACE_FULL_READ,
        }
    ),
    RoleName.ADMIN: frozenset(
        {
            Permission.CORPUS_READ,
            Permission.OWN_RESOURCES_READ,
            Permission.OWN_RESOURCES_WRITE,
            Permission.OWN_RESOURCES_DELETE,
            Permission.TRACE_SUMMARY_READ,
            Permission.TRACE_FULL_READ,
            Permission.COHORT_TEMPLATE_MANAGE,
            Permission.ADMIN_USERS_READ,
            Permission.ADMIN_ROLES_MANAGE,
            Permission.ADMIN_AUDIT_READ,
            Permission.ADMIN_EVALUATIONS_READ,
            Permission.ADMIN_CORPUS_INGEST,
            Permission.ADMIN_METRICS_READ,
        }
    ),
}

# Only this role is ever assigned during self-registration
DEFAULT_SELF_REGISTER_ROLE = RoleName.STUDENT


def permissions_for_roles(role_names: Iterable[str]) -> set[Permission]:
    """Resolve union of permissions granted by a user's roles (deny-by-default)."""
    granted: set[Permission] = set()
    for name in role_names:
        try:
            role = RoleName(name)
        except ValueError:
            continue
        granted.update(ROLE_PERMISSIONS.get(role, frozenset()))
    return granted


def has_permission(role_names: Iterable[str], required: Permission) -> bool:
    """Return True only if at least one assigned role explicitly grants `required`."""
    return required in permissions_for_roles(role_names)
