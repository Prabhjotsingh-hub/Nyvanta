"""Live PostgreSQL + Redis integration tests for Phase 2 Auth, RBAC, Isolation, and Audit.

Run with: pytest -m integration
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from app.core.config import Settings, get_settings
from app.infrastructure.database import dispose_db, get_session_factory, init_db
from app.infrastructure.redis import close_redis, init_redis
from app.main import create_app
from app.models.audit import AuditEvent
from app.models.auth import Role, User, UserRole
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

TEST_JWT_SECRET = "integration-test-jwt-secret-key-at-least-32-bytes-long!"
ORIGIN = "http://localhost:3000"


@pytest.fixture
async def live_client() -> AsyncIterator[AsyncClient]:
    """AsyncClient backed by live PostgreSQL 16 + Redis 7 (rate limiting off for flow tests)."""
    base = get_settings()
    settings = Settings(
        app_env="test",
        database_url=base.database_url,
        database_sync_url=base.database_sync_url,
        redis_url=base.redis_url,
        cors_allowed_origins=[ORIGIN],
        jwt_secret_key=TEST_JWT_SECRET,
        cookie_secure=False,
        auth_rate_limit_enabled=False,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    init_db(settings)
    init_redis(settings)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        await close_redis()
        await dispose_db()


def _unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@nyvanta-test.edu"


@pytest.mark.integration
async def test_register_duplicate_login_refresh_rotation_reuse_and_logout(
    live_client: AsyncClient,
) -> None:
    email = _unique_email("student")
    password = "StrongTestPassword!987"

    # 1. Valid registration assigns `student` only + sets cookies
    reg = await live_client.post(
        "/api/v1/auth/register",
        json={"email": email.upper(), "password": password, "full_name": "Ananya Test"},
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body["user"]["email"] == email
    assert body["user"]["roles"] == ["student"]
    assert body["user"]["tenant_id"] == body["user"]["id"]
    assert "password_hash" not in body["user"]
    access_token = body["access_token"]
    old_refresh = live_client.cookies.get("nyvanta_refresh_token")
    csrf = live_client.cookies.get("nyvanta_csrf_token")
    assert old_refresh and csrf

    # 2. Duplicate registration returns 409 Conflict
    dup = await live_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Duplicate"},
    )
    assert dup.status_code == 409

    # 3. Mass assignment attempt blocked with 422
    esc = await live_client.post(
        "/api/v1/auth/register",
        json={
            "email": _unique_email("esc"),
            "password": password,
            "full_name": "Escalator",
            "roles": ["admin"],
        },
    )
    assert esc.status_code == 422

    # 4. Invalid credentials return generic 401
    bad_login = await live_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword!987"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["message"] == "Invalid email or password."

    # 5. Authenticated /users/me succeeds; unauthenticated fails with 401
    assert (await live_client.get("/api/v1/users/me")).status_code == 401
    me = await live_client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email

    # 6. Refresh without CSRF header rejected with 403
    no_csrf = await live_client.post("/api/v1/auth/refresh", headers={"Origin": ORIGIN})
    assert no_csrf.status_code == 403

    # 7. Valid refresh rotates token
    refreshed = await live_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert refreshed.status_code == 200, refreshed.text
    new_refresh = live_client.cookies.get("nyvanta_refresh_token")
    new_csrf = live_client.cookies.get("nyvanta_csrf_token")
    assert new_refresh and new_csrf and new_refresh != old_refresh

    # 8. Reusing the OLD rotated refresh token triggers family revocation (401)!
    live_client.cookies.clear()
    live_client.cookies.set("nyvanta_refresh_token", old_refresh)
    live_client.cookies.set("nyvanta_csrf_token", new_csrf)
    reuse = await live_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": ORIGIN, "X-CSRF-Token": new_csrf},
    )
    assert reuse.status_code == 401
    # Verify cookies were ACTUALLY cleared in Set-Cookie response header!
    set_cookie_headers = " ".join(reuse.headers.get_list("set-cookie"))
    assert "nyvanta_refresh_token=" in set_cookie_headers
    assert "Max-Age=0" in set_cookie_headers

    # 9. Because entire family was revoked, even the newest token is now rejected!
    live_client.cookies.clear()
    live_client.cookies.set("nyvanta_refresh_token", new_refresh)
    live_client.cookies.set("nyvanta_csrf_token", new_csrf)
    after_revoke = await live_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": ORIGIN, "X-CSRF-Token": new_csrf},
    )
    assert after_revoke.status_code == 401

    # 10. Fresh login + logout revokes session cleanly
    live_client.cookies.clear()
    login_resp = await live_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200
    logout_csrf = live_client.cookies.get("nyvanta_csrf_token")
    assert logout_csrf
    logout_resp = await live_client.post(
        "/api/v1/auth/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": logout_csrf},
    )
    assert logout_resp.status_code == 204


@pytest.mark.integration
async def test_password_change_invalidates_existing_tokens(live_client: AsyncClient) -> None:
    email = _unique_email("pwchange")
    old_pw = "InitialPassword!123"
    new_pw = "UpdatedPassword!456"

    reg = await live_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": old_pw, "full_name": "Pw User"},
    )
    assert reg.status_code == 201
    old_access = reg.json()["access_token"]

    changed = await live_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {old_access}"},
        json={"current_password": old_pw, "new_password": new_pw},
    )
    assert changed.status_code == 200

    # Old access token MUST fail immediately due to incremented token_version
    me_old = await live_client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {old_access}"},
    )
    assert me_old.status_code == 401

    # Old password fails; new password succeeds
    assert (
        await live_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": old_pw},
        )
    ).status_code == 401
    assert (
        await live_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": new_pw},
        )
    ).status_code == 200


@pytest.mark.integration
async def test_rbac_admin_endpoints_and_audit_immutability(live_client: AsyncClient) -> None:
    student_email = _unique_email("std")
    admin_email = _unique_email("adm")
    pw = "RoleTestPassword!123"

    r_student = await live_client.post(
        "/api/v1/auth/register",
        json={"email": student_email, "password": pw, "full_name": "Student User"},
    )
    student_token = r_student.json()["access_token"]
    student_id = r_student.json()["user"]["id"]

    # Student MUST be forbidden from admin endpoints
    assert (
        await live_client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {student_token}"},
        )
    ).status_code == 403
    assert (
        await live_client.patch(
            f"/api/v1/admin/users/{student_id}/roles",
            headers={"Authorization": f"Bearer {student_token}"},
            json={"roles": ["admin"]},
        )
    ).status_code == 403
    assert (
        await live_client.get(
            "/api/v1/admin/audit-events",
            headers={"Authorization": f"Bearer {student_token}"},
        )
    ).status_code == 403

    # Register second user and promote to admin directly in DB (simulating privileged bootstrap)
    r_admin = await live_client.post(
        "/api/v1/auth/register",
        json={"email": admin_email, "password": pw, "full_name": "Admin User"},
    )
    admin_id = uuid.UUID(r_admin.json()["user"]["id"])

    factory = get_session_factory()
    async with factory() as db:
        admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
        db.add(UserRole(user_id=admin_id, role_id=admin_role.id, assigned_by=None))
        await db.commit()

    admin_login = await live_client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": pw},
    )
    admin_token = admin_login.json()["access_token"]

    # Admin can list users, promote student -> researcher, and read audit log
    users_resp = await live_client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert users_resp.status_code == 200
    assert users_resp.json()["total"] >= 2

    role_resp = await live_client.patch(
        f"/api/v1/admin/users/{student_id}/roles",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"roles": ["researcher"]},
    )
    assert role_resp.status_code == 200
    assert role_resp.json()["roles"] == ["researcher"]

    # Student's old access token is invalidated because token_version bumped on role change
    old_student_me = await live_client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert old_student_me.status_code == 401

    audit_resp = await live_client.get(
        "/api/v1/admin/audit-events?action=admin.role_changed",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert audit_resp.status_code == 200
    assert audit_resp.json()["total"] >= 1
    first_event = audit_resp.json()["items"][0]
    assert first_event["action"] == "admin.role_changed"
    event_id = uuid.UUID(first_event["id"])

    # Database trigger MUST reject UPDATE and DELETE on audit_events!
    async with factory() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(
                update(AuditEvent).where(AuditEvent.id == event_id).values(action="tampered")
            )
        await db.rollback()

    async with factory() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(delete(AuditEvent).where(AuditEvent.id == event_id))
        await db.rollback()

    async with factory() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(text("TRUNCATE TABLE audit_events"))
        await db.rollback()

    # Check DB CHECK constraint rejects uppercase email
    async with factory() as db:
        bad_user = User(
            id=uuid.uuid4(),
            email="UPPER@EXAMPLE.COM",
            password_hash="x" * 40,
            full_name="Bad Email",
            tenant_id=uuid.uuid4(),
        )
        db.add(bad_user)
        with pytest.raises(IntegrityError):
            await db.flush()
        await db.rollback()

    # Confirm pgvector extension still present alongside Phase 2 tables
    async with factory() as db:
        ext = (
            await db.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
        ).scalar_one_or_none()
        assert ext == "vector"


@pytest.mark.integration
async def test_login_lockout_rate_limiting_returns_429() -> None:
    base = get_settings()
    settings = Settings(
        app_env="test",
        database_url=base.database_url,
        database_sync_url=base.database_sync_url,
        redis_url=base.redis_url,
        cors_allowed_origins=[ORIGIN],
        jwt_secret_key=TEST_JWT_SECRET,
        cookie_secure=False,
        auth_rate_limit_enabled=True,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    init_db(settings)
    init_redis(settings)
    email = _unique_email("lockout")
    from app.infrastructure.redis import get_redis_client

    redis = get_redis_client()
    await redis.delete("rl:auth_login_ip:127.0.0.1", f"auth_fail:{email}")
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            for _ in range(5):
                resp = await client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": "WrongPassword!123"},
                )
                assert resp.status_code == 401
            blocked = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "WrongPassword!123"},
            )
            assert blocked.status_code == 429
            assert blocked.json()["code"] == "RATE_LIMITED"
            assert "Retry-After" in blocked.headers
    finally:
        await close_redis()
        await dispose_db()
