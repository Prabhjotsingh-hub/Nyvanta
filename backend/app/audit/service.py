"""Append-only security audit event recording and querying.

Exposes NO update or delete methods; immutability is also enforced by PostgreSQL
triggers `trg_audit_events_immutable` (UPDATE/DELETE) and `trg_audit_events_no_truncate`.
"""

import ipaddress
import uuid
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import redact_value
from app.models.audit import AuditEvent

AuditOutcome = Literal["success", "denied", "error"]
MAX_RESOURCE_ID_LENGTH = 128


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively strip any secret-bearing keys across dicts, lists, and tuples."""
    if not details:
        return {}
    sanitized = redact_value(details)
    return sanitized if isinstance(sanitized, dict) else {}


def _normalize_ip(raw_ip: str | None) -> str | None:
    """Validate IP literal and reject IPv6 zone IDs unsupported by PostgreSQL INET."""
    if not raw_ip:
        return None
    stripped = raw_ip.strip()
    if "%" in stripped:
        return None
    try:
        return str(ipaddress.ip_address(stripped))
    except ValueError:
        return None


def _bound_resource_id(raw_id: str | None) -> str | None:
    if raw_id is None:
        return None
    return raw_id[:MAX_RESOURCE_ID_LENGTH]


async def record_audit_event(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    outcome: AuditOutcome,
    request_id: str,
    actor_user_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    resource_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append a new immutable AuditEvent row to the current DB session."""
    event = AuditEvent(
        actor_user_id=actor_user_id,
        tenant_id=tenant_id,
        action=action[:100],
        resource_type=resource_type[:100],
        resource_id=_bound_resource_id(resource_id),
        ip_address=_normalize_ip(ip_address),
        request_id=request_id[:128],
        outcome=outcome,
        details=_sanitize_details(details),
    )
    db.add(event)
    return event


async def list_audit_events(
    db: AsyncSession,
    *,
    limit: int = 50,
    offset: int = 0,
    actor_user_id: uuid.UUID | None = None,
    action: str | None = None,
    outcome: str | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
) -> tuple[list[AuditEvent], int]:
    """Query paginated audit events ordered newest-first with optional filters."""
    conditions = []
    if actor_user_id is not None:
        conditions.append(AuditEvent.actor_user_id == actor_user_id)
    if action is not None:
        conditions.append(AuditEvent.action == action)
    if outcome is not None:
        conditions.append(AuditEvent.outcome == outcome)
    if from_ts is not None:
        conditions.append(AuditEvent.created_at >= from_ts)
    if to_ts is not None:
        conditions.append(AuditEvent.created_at <= to_ts)

    count_stmt = select(func.count(AuditEvent.id))
    data_stmt = (
        select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)
    )
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = int((await db.execute(count_stmt)).scalar_one())
    items = list((await db.execute(data_stmt)).scalars().all())
    return items, total
