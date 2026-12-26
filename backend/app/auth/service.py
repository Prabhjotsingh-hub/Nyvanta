"""Authentication, session rotation, password-change, and role-management services.

Global PostgreSQL lock order (deadlock-free across all mutating auth operations):
    1. `roles` row (`name = 'admin'`, FOR UPDATE) — only in `update_user_roles`
       when potentially removing the `admin` role.
    2. `users` row (`id = target_user_id`, FOR UPDATE) — locked BEFORE any
       `refresh_tokens` or `user_roles` mutation so READ COMMITTED cannot allow
       a concurrent rotation to escape password-change or logout revocation.
    3. `refresh_tokens` / `user_roles` rows.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_event
from app.auth.permissions import DEFAULT_SELF_REGISTER_ROLE, RoleName
from app.auth.security import (
    create_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password_async,
    password_needs_rehash,
    verify_dummy_password_async,
    verify_password_async,
)
from app.core.config import Settings
from app.core.exceptions import NyvantaError
from app.models.auth import RefreshToken, Role, User, UserRole

DUPLICATE_EMAIL_CONSTRAINTS = frozenset({"ix_users_email", "users_email_key"})


@dataclass(frozen=True)
class IssuedSession:
    """Tokens issued upon registration, login, or refresh rotation."""

    user: User
    access_token: str
    expires_in: int
    raw_refresh_token: str
    csrf_token: str


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _is_duplicate_email_integrity_error(exc: IntegrityError) -> bool:
    """Match PostgreSQL unique violation (23505) specifically on the email index."""
    orig = exc.orig
    if orig is None:
        return False
    pgcode = getattr(orig, "pgcode", None) or getattr(orig, "sqlstate", None)
    constraint_name = getattr(orig, "constraint_name", None)
    diag = getattr(orig, "diag", None)
    if constraint_name is None and diag is not None:
        constraint_name = getattr(diag, "constraint_name", None)
    if pgcode == "23505" and constraint_name in DUPLICATE_EMAIL_CONSTRAINTS:
        return True
    # Fallback for asyncpg wrapped errors carrying constraint_name directly in message
    cause = getattr(orig, "__cause__", None)
    cause_sqlstate = getattr(cause, "sqlstate", None) if cause is not None else None
    cause_constraint = getattr(cause, "constraint_name", None) if cause is not None else None
    return cause_sqlstate == "23505" and cause_constraint in DUPLICATE_EMAIL_CONSTRAINTS


async def _get_role_by_name(db: AsyncSession, role_name: str, *, for_update: bool = False) -> Role:
    stmt = select(Role).where(Role.name == role_name)
    if for_update:
        stmt = stmt.with_for_update()
    role = (await db.execute(stmt)).scalar_one_or_none()
    if role is None:
        raise RuntimeError(f"Required RBAC role '{role_name}' is not seeded in database.")
    return role


async def _lock_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Acquire FOR NO KEY UPDATE lock on `users` before mutating tokens or roles.

    Serializes all `refresh_tokens`/`user_roles`/`token_version` mutations while
    remaining compatible with PostgreSQL FK `FOR KEY SHARE` locks taken when
    inserting into `audit_events(actor_user_id)` — preventing 2-admin deadlocks.
    """
    stmt = select(User).where(User.id == user_id).with_for_update(key_share=True)
    return (await db.execute(stmt)).scalar_one_or_none()


async def _atomic_bump_token_version(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Atomically increment token_version in SQL and return the new value."""
    result = await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(token_version=User.token_version + 1)
        .returning(User.token_version)
    )
    return int(result.scalar_one())


async def _issue_refresh_token_row(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    settings: Settings,
    family_id: uuid.UUID | None = None,
) -> tuple[RefreshToken, str]:
    raw_token = generate_opaque_token(48)
    now = datetime.now(UTC)
    row = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_opaque_token(raw_token),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(row)
    await db.flush()
    return row, raw_token


async def _issue_session_for_user(
    db: AsyncSession,
    *,
    user: User,
    settings: Settings,
    family_id: uuid.UUID | None = None,
    token_version_override: int | None = None,
) -> tuple[IssuedSession, RefreshToken]:
    refresh_row, raw_refresh = await _issue_refresh_token_row(
        db,
        user_id=user.id,
        settings=settings,
        family_id=family_id,
    )
    tv = token_version_override if token_version_override is not None else user.token_version
    access_token, expires_in = create_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        roles=user.role_names,
        token_version=tv,
        settings=settings,
    )
    csrf_token = generate_csrf_token()
    session = IssuedSession(
        user=user,
        access_token=access_token,
        expires_in=expires_in,
        raw_refresh_token=raw_refresh,
        csrf_token=csrf_token,
    )
    return session, refresh_row


async def _revoke_token_family(
    db: AsyncSession,
    *,
    family_id: uuid.UUID,
    reason: str,
) -> None:
    now = datetime.now(UTC)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )


async def _revoke_all_user_tokens(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    reason: str,
) -> None:
    now = datetime.now(UTC)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    request_id: str,
    ip_address: str | None,
    settings: Settings,
) -> IssuedSession:
    """Register a new user strictly with the default `student` role.

    Performs a lightweight duplicate-email pre-check to avoid exhausting the
    Argon2id semaphore on repeated duplicate retries (note: /register already
    returns 409 on duplicate email), while preserving the UNIQUE constraint +
    SQLSTATE 23505 handler for concurrent registration races.
    """
    normalized_email = _normalize_email(email)

    existing_id = (
        await db.execute(select(User.id).where(User.email == normalized_email))
    ).scalar_one_or_none()
    if existing_id is not None:
        await record_audit_event(
            db,
            action="auth.register.duplicate",
            resource_type="user",
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "email_already_exists"},
        )
        await db.commit()
        raise NyvantaError(
            code="CONFLICT",
            message="An account with this email already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user_id = uuid.uuid4()
    student_role = await _get_role_by_name(db, DEFAULT_SELF_REGISTER_ROLE.value)

    user = User(
        id=user_id,
        email=normalized_email,
        password_hash=await hash_password_async(password),
        full_name=full_name.strip(),
        is_active=True,
        tenant_id=user_id,  # Single-user workspace isolation (Phase 0 invariant)
        token_version=1,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if _is_duplicate_email_integrity_error(exc):
            await record_audit_event(
                db,
                action="auth.register.duplicate",
                resource_type="user",
                outcome="denied",
                request_id=request_id,
                ip_address=ip_address,
                details={"reason": "email_already_exists"},
            )
            await db.commit()
            raise NyvantaError(
                code="CONFLICT",
                message="An account with this email already exists.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc
        raise

    db.add(
        UserRole(
            user_id=user.id,
            role_id=student_role.id,
            assigned_by=None,
        )
    )
    await db.flush()
    await db.refresh(user, attribute_names=["role_assignments"])

    session, refresh_row = await _issue_session_for_user(db, user=user, settings=settings)
    await record_audit_event(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        tenant_id=user.tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={
            "assigned_role": student_role.name,
            "session_family_id": str(refresh_row.family_id),
        },
    )
    await db.commit()
    return session


async def authenticate_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    request_id: str,
    ip_address: str | None,
    settings: Settings,
) -> tuple[IssuedSession | None, str]:
    """Authenticate credentials with timing-attack defense. Returns (session, normalized_email)."""
    normalized_email = _normalize_email(email)
    stmt = select(User).where(User.email == normalized_email)
    user = (await db.execute(stmt)).scalar_one_or_none()

    if user is None:
        await verify_dummy_password_async(password)
        await record_audit_event(
            db,
            action="auth.login.failed",
            resource_type="user",
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "invalid_credentials"},
        )
        await db.commit()
        return None, normalized_email

    if not await verify_password_async(password, user.password_hash):
        await record_audit_event(
            db,
            action="auth.login.failed",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            tenant_id=user.tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "invalid_credentials"},
        )
        await db.commit()
        return None, normalized_email

    if not user.is_active:
        await record_audit_event(
            db,
            action="auth.login.failed",
            resource_type="user",
            resource_id=str(user.id),
            actor_user_id=user.id,
            tenant_id=user.tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "account_inactive"},
        )
        await db.commit()
        return None, normalized_email

    if password_needs_rehash(user.password_hash):
        user.password_hash = await hash_password_async(password)

    session, refresh_row = await _issue_session_for_user(db, user=user, settings=settings)
    await record_audit_event(
        db,
        action="auth.login.success",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        tenant_id=user.tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={"session_family_id": str(refresh_row.family_id)},
    )
    await db.commit()
    return session, normalized_email


async def rotate_refresh_token(
    db: AsyncSession,
    *,
    raw_refresh_token: str,
    request_id: str,
    ip_address: str | None,
    settings: Settings,
) -> IssuedSession:
    """Atomically rotate a refresh token with parent-User lock ordering.

    Locks `users` BEFORE `refresh_tokens` so PostgreSQL READ COMMITTED cannot
    allow a newly inserted rotated token to survive a concurrent password change
    or logout. Only replay of a genuinely *rotated* token triggers family-wide
    revocation and global `token_version` bump.
    """
    token_hash = hash_opaque_token(raw_refresh_token)
    now = datetime.now(UTC)

    # Step 1: Read immutable user_id without lock so we can acquire locks in strict order.
    token_user_id = (
        await db.execute(select(RefreshToken.user_id).where(RefreshToken.token_hash == token_hash))
    ).scalar_one_or_none()

    if token_user_id is None:
        await record_audit_event(
            db,
            action="auth.refresh.failed",
            resource_type="refresh_token",
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "token_not_found"},
        )
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Step 2: Lock parent User row first (consistent lock order across all auth mutations).
    user = await _lock_user(db, token_user_id)

    # Step 3: Lock the RefreshToken row after User.
    existing = (
        await db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        )
    ).scalar_one_or_none()

    if existing is None:
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    tenant_id = user.tenant_id if user is not None else None

    if existing.revoked_at is not None:
        is_genuine_rotation_replay = (
            existing.revoked_reason == "rotated" or existing.replaced_by_id is not None
        )
        if is_genuine_rotation_replay:
            # Theft/reuse of an already-rotated token: revoke entire family + bump token_version
            await _revoke_token_family(db, family_id=existing.family_id, reason="reuse_detected")
            if user is not None:
                await _atomic_bump_token_version(db, user.id)
            await record_audit_event(
                db,
                action="auth.refresh.reuse_detected",
                resource_type="refresh_token",
                resource_id=str(existing.family_id),
                actor_user_id=existing.user_id,
                tenant_id=tenant_id,
                outcome="denied",
                request_id=request_id,
                ip_address=ip_address,
                details={"reason": "rotated_token_reused_family_revoked"},
            )
            await db.commit()
            raise NyvantaError(
                code="UNAUTHORIZED",
                message="Session has been revoked. Please sign in again.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        # Replay of a logged-out, expired, or previously invalidated token:
        # return 401 WITHOUT bumping global token_version (protects other active devices).
        await record_audit_event(
            db,
            action="auth.refresh.revoked_replay",
            resource_type="refresh_token",
            resource_id=str(existing.family_id),
            actor_user_id=existing.user_id,
            tenant_id=tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"revoked_reason": existing.revoked_reason},
        )
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if existing.expires_at <= now:
        existing.revoked_at = now
        existing.revoked_reason = "expired"
        await record_audit_event(
            db,
            action="auth.refresh.expired",
            resource_type="refresh_token",
            resource_id=str(existing.id),
            actor_user_id=existing.user_id,
            tenant_id=tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
        )
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if user is None or not user.is_active:
        await _revoke_token_family(db, family_id=existing.family_id, reason="inactive_user")
        await record_audit_event(
            db,
            action="auth.refresh.inactive_user",
            resource_type="refresh_token",
            resource_id=str(existing.family_id),
            actor_user_id=existing.user_id,
            tenant_id=tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
        )
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Invalid or expired session.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    new_session, new_row = await _issue_session_for_user(
        db,
        user=user,
        settings=settings,
        family_id=existing.family_id,
    )
    existing.revoked_at = now
    existing.revoked_reason = "rotated"
    existing.replaced_by_id = new_row.id

    await record_audit_event(
        db,
        action="auth.refresh.rotated",
        resource_type="refresh_token",
        resource_id=str(new_row.id),
        actor_user_id=user.id,
        tenant_id=user.tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={"session_family_id": str(existing.family_id)},
    )
    await db.commit()
    return new_session


async def logout_session(
    db: AsyncSession,
    *,
    raw_refresh_token: str | None,
    actor_user_id: uuid.UUID | None,
    revoke_all_if_no_cookie: bool = False,
    request_id: str,
    ip_address: str | None,
) -> None:
    """Revoke refresh session safely using parent-User lock ordering."""
    revoked_family_id: str | None = None
    resolved_user_id = actor_user_id
    resolved_tenant_id: uuid.UUID | None = None
    revoked_scope = "none"

    token_user_id: uuid.UUID | None = None
    token_family_id: uuid.UUID | None = None
    if raw_refresh_token:
        token_hash = hash_opaque_token(raw_refresh_token)
        row = (
            await db.execute(
                select(RefreshToken.user_id, RefreshToken.family_id).where(
                    RefreshToken.token_hash == token_hash
                )
            )
        ).first()
        if row is not None:
            token_user_id = row[0]
            token_family_id = row[1]

    lock_target_user_id = actor_user_id if actor_user_id is not None else token_user_id
    if lock_target_user_id is not None:
        locked_user = await _lock_user(db, lock_target_user_id)
        if locked_user is not None:
            resolved_user_id = locked_user.id
            resolved_tenant_id = locked_user.tenant_id

    if token_family_id is not None:
        if actor_user_id is not None and token_user_id != actor_user_id:
            # Cross-user cookie mismatch: never attribute or lock victim user in audit log.
            await record_audit_event(
                db,
                action="auth.logout",
                resource_type="refresh_token",
                resource_id=None,
                actor_user_id=resolved_user_id,
                tenant_id=resolved_tenant_id,
                outcome="denied",
                request_id=request_id,
                ip_address=ip_address,
                details={"reason": "refresh_cookie_user_mismatch", "family_revoked": False},
            )
            await db.commit()
            return
        await _revoke_token_family(db, family_id=token_family_id, reason="logout")
        revoked_family_id = str(token_family_id)
        revoked_scope = "family"
    elif revoke_all_if_no_cookie and resolved_user_id is not None:
        await _revoke_all_user_tokens(db, user_id=resolved_user_id, reason="logout")
        await _atomic_bump_token_version(db, resolved_user_id)
        revoked_scope = "all_user_sessions"

    await record_audit_event(
        db,
        action="auth.logout",
        resource_type="refresh_token",
        resource_id=revoked_family_id,
        actor_user_id=resolved_user_id,
        tenant_id=resolved_tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={"family_revoked": revoked_family_id is not None, "scope": revoked_scope},
    )
    await db.commit()


async def change_user_password(
    db: AsyncSession,
    *,
    user: User,
    current_password: str,
    new_password: str,
    request_id: str,
    ip_address: str | None,
) -> None:
    """Verify password, update Argon2id hash, atomically invalidate all sessions."""
    # Lock parent User row first so concurrent refresh rotation cannot insert an active descendant
    locked_user = await _lock_user(db, user.id)
    if locked_user is None or not locked_user.is_active:
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Session is no longer valid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not await verify_password_async(current_password, locked_user.password_hash):
        await record_audit_event(
            db,
            action="auth.password_change.failed",
            resource_type="user",
            resource_id=str(locked_user.id),
            actor_user_id=locked_user.id,
            tenant_id=locked_user.tenant_id,
            outcome="denied",
            request_id=request_id,
            ip_address=ip_address,
            details={"reason": "current_password_mismatch"},
        )
        await db.commit()
        raise NyvantaError(
            code="UNAUTHORIZED",
            message="Current password is incorrect.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if current_password == new_password:
        raise NyvantaError(
            code="VALIDATION_ERROR",
            message="New password must differ from the current password.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    locked_user.password_hash = await hash_password_async(new_password)
    new_tv = await _atomic_bump_token_version(db, locked_user.id)
    await _revoke_all_user_tokens(db, user_id=locked_user.id, reason="password_change")

    await record_audit_event(
        db,
        action="auth.password_changed",
        resource_type="user",
        resource_id=str(locked_user.id),
        actor_user_id=locked_user.id,
        tenant_id=locked_user.tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={"all_sessions_revoked": True, "new_token_version": new_tv},
    )
    await db.commit()


async def list_users(
    db: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[User], int]:
    """Return paginated users ordered newest-first."""
    total = int((await db.execute(select(func.count(User.id)))).scalar_one())
    stmt = select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
    users = list((await db.execute(stmt)).scalars().all())
    return users, total


async def update_user_roles(
    db: AsyncSession,
    *,
    actor: User,
    target_user_id: uuid.UUID,
    new_role_names: list[RoleName],
    request_id: str,
    ip_address: str | None,
) -> User:
    """Atomically replace a user's roles under strict lock ordering.

    Lock order:
        1. `roles` (`name='admin'`, FOR UPDATE) when `admin` is not in desired roles.
        2. `users` (`id=target_user_id`, FOR UPDATE).
        3. Explicit SQL DELETE + INSERT on `user_roles`.
        4. Atomic SQL `token_version = token_version + 1`.
    """
    desired = sorted({r.value for r in new_role_names})
    if not desired:
        raise NyvantaError(
            code="VALIDATION_ERROR",
            message="At least one role must be assigned.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    # Acquire `admin` role lock BEFORE locking `target` User to guarantee deadlock freedom.
    locked_admin_role: Role | None = None
    if RoleName.ADMIN.value not in desired:
        locked_admin_role = await _get_role_by_name(db, RoleName.ADMIN.value, for_update=True)

    target = await _lock_user(db, target_user_id)
    if target is None:
        raise NyvantaError(
            code="NOT_FOUND",
            message="User not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # Read authoritative previous roles directly from DB AFTER acquiring FOR UPDATE locks.
    previous_roles = sorted(
        (
            await db.execute(
                select(Role.name)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == target.id)
            )
        )
        .scalars()
        .all()
    )

    # Sole-active-admin guard: only blocks demoting an *active* admin when <= 1 active admin exists
    if (
        target.is_active
        and RoleName.ADMIN.value in previous_roles
        and (RoleName.ADMIN.value not in desired)
    ):
        assert locked_admin_role is not None
        active_admin_count = int(
            (
                await db.execute(
                    select(func.count(UserRole.user_id))
                    .join(User, User.id == UserRole.user_id)
                    .where(UserRole.role_id == locked_admin_role.id, User.is_active.is_(True))
                )
            ).scalar_one()
        )
        if active_admin_count <= 1:
            await record_audit_event(
                db,
                action="admin.role_change.denied",
                resource_type="user",
                resource_id=str(target.id),
                actor_user_id=actor.id,
                tenant_id=actor.tenant_id,
                outcome="denied",
                request_id=request_id,
                ip_address=ip_address,
                details={"reason": "sole_active_admin"},
            )
            await db.commit()
            raise NyvantaError(
                code="CONFLICT",
                message="Cannot remove the admin role from the sole active administrator.",
                status_code=status.HTTP_409_CONFLICT,
            )

    roles_rows = list(
        (await db.execute(select(Role).where(Role.name.in_(desired)))).scalars().all()
    )
    role_map = {r.name: r for r in roles_rows}
    missing = [name for name in desired if name not in role_map]
    if missing:
        raise NyvantaError(
            code="VALIDATION_ERROR",
            message=f"Unknown or unseeded role(s): {', '.join(missing)}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    # Explicit SQL DELETE + INSERT (never rely on stale ORM relationship collection)
    await db.execute(delete(UserRole).where(UserRole.user_id == target.id))
    for rname in desired:
        db.add(
            UserRole(
                user_id=target.id,
                role_id=role_map[rname].id,
                assigned_by=actor.id,
            )
        )

    new_tv = await _atomic_bump_token_version(db, target.id)
    await db.flush()
    await db.refresh(target, attribute_names=["role_assignments", "token_version"])

    await record_audit_event(
        db,
        action="admin.role_changed",
        resource_type="user",
        resource_id=str(target.id),
        actor_user_id=actor.id,
        tenant_id=actor.tenant_id,
        outcome="success",
        request_id=request_id,
        ip_address=ip_address,
        details={
            "previous_roles": previous_roles,
            "new_roles": desired,
            "new_token_version": new_tv,
        },
    )
    await db.commit()
    return target
