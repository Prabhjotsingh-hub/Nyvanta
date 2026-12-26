"""PostgreSQL 16 concurrency & Phase 2.1 security regression tests.

Uses independent database sessions and deterministic asyncio coordination
(no arbitrary sleep delays) against real PostgreSQL + Redis.
Run with: pytest -m integration
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator

import pytest
from app.auth.permissions import RoleName
from app.auth.service import (
    _is_duplicate_email_integrity_error,
    change_user_password,
    logout_session,
    register_user,
    rotate_refresh_token,
    update_user_roles,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import NyvantaError
from app.infrastructure.database import dispose_db, get_session_factory, init_db
from app.infrastructure.redis import close_redis, init_redis
from app.main import create_app
from app.models.auth import RefreshToken, Role, User, UserRole
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

TEST_JWT_SECRET = "phase-2-1-concurrency-jwt-secret-key-at-least-32-bytes!"
ORIGIN = "http://localhost:3000"


def _make_settings() -> Settings:
    base = get_settings()
    return Settings(
        app_env="test",
        database_url=base.database_url,
        database_sync_url=base.database_sync_url,
        redis_url=base.redis_url,
        cors_allowed_origins=[ORIGIN],
        jwt_secret_key=TEST_JWT_SECRET,
        cookie_secure=False,
        auth_rate_limit_enabled=False,
    )


@pytest.fixture
async def pg_env() -> AsyncIterator[Settings]:
    cfg = _make_settings()
    init_db(cfg)
    init_redis(cfg)
    try:
        yield cfg
    finally:
        await close_redis()
        await dispose_db()


def _uniq_email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@nyvanta-race.edu"


@pytest.mark.integration
async def test_refresh_vs_password_change_leaves_zero_active_tokens(pg_env: Settings) -> None:
    factory = get_session_factory()
    email = _uniq_email("pw-race")
    pw = "InitialRacePass!123"
    new_pw = "UpdatedRacePass!456"

    async with factory() as db:
        session = await register_user(
            db,
            email=email,
            password=pw,
            full_name="Race User",
            request_id="req_init",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        user_id = session.user.id
        raw_rt = session.raw_refresh_token

    barrier = asyncio.Barrier(2)

    async def run_refresh() -> None:
        async with factory() as db:
            await barrier.wait()
            with contextlib.suppress(NyvantaError):
                await rotate_refresh_token(
                    db,
                    raw_refresh_token=raw_rt,
                    request_id="req_refresh",
                    ip_address="127.0.0.1",
                    settings=pg_env,
                )

    async def run_pw_change() -> None:
        async with factory() as db:
            user = (await db.execute(select(User).where(User.id == user_id))).scalar_one()
            await barrier.wait()
            await change_user_password(
                db,
                user=user,
                current_password=pw,
                new_password=new_pw,
                request_id="req_pwchg",
                ip_address="127.0.0.1",
            )

    await asyncio.gather(run_refresh(), run_pw_change())

    # After both complete: if pw_change ran first, refresh failed (0 active tokens).
    # If refresh ran first, pw_change waited on the User FOR UPDATE lock and revoked
    # the newly inserted descendant too (0 active tokens)!
    async with factory() as db:
        active_count = (
            await db.execute(
                select(func.count(RefreshToken.id)).where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        ).scalar_one()
        assert active_count == 0


@pytest.mark.integration
async def test_refresh_vs_logout_leaves_zero_active_tokens_in_family(pg_env: Settings) -> None:
    factory = get_session_factory()
    email = _uniq_email("logout-race")
    pw = "LogoutRacePass!123"

    async with factory() as db:
        session = await register_user(
            db,
            email=email,
            password=pw,
            full_name="Logout Race",
            request_id="req_init",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        user_id = session.user.id
        raw_rt = session.raw_refresh_token
        fam_id = (
            await db.execute(select(RefreshToken.family_id).where(RefreshToken.user_id == user_id))
        ).scalar_one()

    barrier = asyncio.Barrier(2)

    async def run_refresh() -> None:
        async with factory() as db:
            await barrier.wait()
            with contextlib.suppress(NyvantaError):
                await rotate_refresh_token(
                    db,
                    raw_refresh_token=raw_rt,
                    request_id="req_ref",
                    ip_address="127.0.0.1",
                    settings=pg_env,
                )

    async def run_logout() -> None:
        async with factory() as db:
            await barrier.wait()
            await logout_session(
                db,
                raw_refresh_token=raw_rt,
                actor_user_id=user_id,
                request_id="req_lo",
                ip_address="127.0.0.1",
            )

    await asyncio.gather(run_refresh(), run_logout())

    async with factory() as db:
        active_count = (
            await db.execute(
                select(func.count(RefreshToken.id)).where(
                    RefreshToken.family_id == fam_id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        ).scalar_one()
        assert active_count == 0


@pytest.mark.integration
async def test_logged_out_token_replay_does_not_kill_other_device(pg_env: Settings) -> None:
    app = create_app(pg_env)
    app.dependency_overrides[get_settings] = lambda: pg_env
    email = _uniq_email("multidev")
    pw = "MultiDevicePass!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c_a:
        r_a = await c_a.post(
            "/api/v1/auth/register",
            json={"email": email, "password": pw, "full_name": "Multi Device"},
        )
        assert r_a.status_code == 201
        rt_a = c_a.cookies.get("nyvanta_refresh_token")
        csrf_a = c_a.cookies.get("nyvanta_csrf_token")
        assert rt_a and csrf_a

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as c_b:
            r_b = await c_b.post("/api/v1/auth/login", json={"email": email, "password": pw})
            assert r_b.status_code == 200
            access_b = r_b.json()["access_token"]

            # Logout Device A
            lo = await c_a.post(
                "/api/v1/auth/logout",
                headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_a},
            )
            assert lo.status_code == 204

            # Replay Device A's logged-out refresh token
            c_a.cookies.clear()
            c_a.cookies.set("nyvanta_refresh_token", rt_a)
            c_a.cookies.set("nyvanta_csrf_token", csrf_a)
            replay = await c_a.post(
                "/api/v1/auth/refresh",
                headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_a},
            )
            assert replay.status_code == 401

            # Device B's access JWT MUST STILL WORK (global token_version was NOT bumped)!
            me_b = await c_b.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {access_b}"},
            )
            assert me_b.status_code == 200


@pytest.mark.integration
async def test_concurrent_role_updates_and_atomic_token_version(pg_env: Settings) -> None:
    factory = get_session_factory()
    pw = "RoleRacePass!123"

    async with factory() as db:
        adm = await register_user(
            db,
            email=_uniq_email("adm-op"),
            password=pw,
            full_name="Operator Admin",
            request_id="req_adm",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        tgt = await register_user(
            db,
            email=_uniq_email("tgt-role"),
            password=pw,
            full_name="Target User",
            request_id="req_tgt",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        adm_id = adm.user.id
        tgt_id = tgt.user.id
        initial_tv = tgt.user.token_version

    barrier = asyncio.Barrier(2)

    async def apply_roles(role_list: list[RoleName], req_id: str) -> None:
        async with factory() as db:
            actor = (await db.execute(select(User).where(User.id == adm_id))).scalar_one()
            await barrier.wait()
            await update_user_roles(
                db,
                actor=actor,
                target_user_id=tgt_id,
                new_role_names=role_list,
                request_id=req_id,
                ip_address="127.0.0.1",
            )

    # Zero IntegrityError/500 and BOTH token_version increments must be preserved (+2)!
    await asyncio.gather(
        apply_roles([RoleName.RESEARCHER], "req_r1"),
        apply_roles([RoleName.FACULTY], "req_r2"),
    )

    async with factory() as db:
        final_user = (await db.execute(select(User).where(User.id == tgt_id))).scalar_one()
        assert final_user.token_version == initial_tv + 2
        assert final_user.role_names in (["researcher"], ["faculty"])


@pytest.mark.integration
async def test_inactive_admin_demotable_when_one_active_admin_exists(pg_env: Settings) -> None:
    factory = get_session_factory()
    pw = "InactAdmPass!123"

    async with factory() as db:
        admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
        # Temporarily isolate by querying/deactivating any pre-existing test admins in a single tx?
        # Safer: create two fresh admins and assert inactive demotion succeeds regardless of count.
        act = await register_user(
            db,
            email=_uniq_email("act-adm"),
            password=pw,
            full_name="Active Admin",
            request_id="req_act",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        inact = await register_user(
            db,
            email=_uniq_email("inact-adm"),
            password=pw,
            full_name="Inactive Admin",
            request_id="req_inact",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        db.add(UserRole(user_id=act.user.id, role_id=admin_role.id))
        db.add(UserRole(user_id=inact.user.id, role_id=admin_role.id))
        await db.execute(
            text("UPDATE users SET is_active = false WHERE id = :uid"),
            {"uid": inact.user.id},
        )
        await db.commit()
        act_id = act.user.id
        inact_id = inact.user.id

    async with factory() as db:
        actor = (await db.execute(select(User).where(User.id == act_id))).scalar_one()
        demoted = await update_user_roles(
            db,
            actor=actor,
            target_user_id=inact_id,
            new_role_names=[RoleName.STUDENT],
            request_id="req_demote_inact",
            ip_address="127.0.0.1",
        )
        assert demoted.role_names == ["student"]


@pytest.mark.integration
async def test_logout_bearer_recovery_without_csrf_and_admin_query_checks(
    pg_env: Settings,
) -> None:
    app = create_app(pg_env)
    app.dependency_overrides[get_settings] = lambda: pg_env
    email = _uniq_email("csrf-rec")
    pw = "CsrfRecoveryPass!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        reg = await c.post(
            "/api/v1/auth/register",
            json={"email": email, "password": pw, "full_name": "Csrf Recovery"},
        )
        assert reg.status_code == 201
        tok = reg.json()["access_token"]
        uid = uuid.UUID(reg.json()["user"]["id"])
        rt = c.cookies.get("nyvanta_refresh_token")
        assert rt

        # Missing BOTH CSRF header/cookie and Bearer -> 403
        c.cookies.clear()
        c.cookies.set("nyvanta_refresh_token", rt)
        denied = await c.post("/api/v1/auth/logout", headers={"Origin": ORIGIN})
        assert denied.status_code == 403

        # Missing CSRF cookie BUT valid Bearer JWT -> 204 and revokes refresh token server-side!
        ok_lo = await c.post(
            "/api/v1/auth/logout",
            headers={"Origin": ORIGIN, "Authorization": f"Bearer {tok}"},
        )
        assert ok_lo.status_code == 204
        assert "Max-Age=0" in " ".join(ok_lo.headers.get_list("set-cookie"))

        factory = get_session_factory()
        async with factory() as db:
            active = (
                await db.execute(
                    select(func.count(RefreshToken.id)).where(
                        RefreshToken.user_id == uid,
                        RefreshToken.revoked_at.is_(None),
                    )
                )
            ).scalar_one()
            assert active == 0

            # Promote to admin to test naive timestamp rejection + no-store header
            admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
            db.add(UserRole(user_id=uid, role_id=admin_role.id))
            await db.commit()

        adm_login = await c.post("/api/v1/auth/login", json={"email": email, "password": pw})
        adm_tok = adm_login.json()["access_token"]

        naive = await c.get(
            "/api/v1/admin/audit-events?from_ts=2026-12-26T00:00:00",
            headers={"Authorization": f"Bearer {adm_tok}"},
        )
        assert naive.status_code == 422

        users_resp = await c.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {adm_tok}"},
        )
        assert users_resp.status_code == 200
        assert users_resp.headers.get("cache-control") == "no-store"


def test_duplicate_email_integrity_error_matcher_is_exact() -> None:
    class _FakeOrig:
        def __init__(self, pgcode: str, constraint_name: str) -> None:
            self.pgcode = pgcode
            self.constraint_name = constraint_name

    dup_exc = IntegrityError("INSERT", {}, _FakeOrig("23505", "ix_users_email"))  # type: ignore[arg-type]
    other_exc = IntegrityError("INSERT", {}, _FakeOrig("23514", "ck_users_email_lowercase"))  # type: ignore[arg-type]
    assert _is_duplicate_email_integrity_error(dup_exc) is True
    assert _is_duplicate_email_integrity_error(other_exc) is False


@pytest.mark.integration
async def test_two_admins_concurrent_mutual_role_update_no_deadlock(pg_env: Settings) -> None:
    factory = get_session_factory()
    pw = "MutualAdminPass!123"

    async with factory() as db:
        admin_role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one()
        a = await register_user(
            db,
            email=_uniq_email("mut-a"),
            password=pw,
            full_name="Admin A",
            request_id="req_ma",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        b = await register_user(
            db,
            email=_uniq_email("mut-b"),
            password=pw,
            full_name="Admin B",
            request_id="req_mb",
            ip_address="127.0.0.1",
            settings=pg_env,
        )
        db.add(UserRole(user_id=a.user.id, role_id=admin_role.id))
        db.add(UserRole(user_id=b.user.id, role_id=admin_role.id))
        await db.commit()
        a_id, b_id = a.user.id, b.user.id

    barrier = asyncio.Barrier(2)

    async def mutual_update(actor_id: uuid.UUID, target_id: uuid.UUID, extra: RoleName) -> None:
        async with factory() as db:
            actor = (await db.execute(select(User).where(User.id == actor_id))).scalar_one()
            await barrier.wait()
            await update_user_roles(
                db,
                actor=actor,
                target_user_id=target_id,
                new_role_names=[RoleName.ADMIN, extra],
                request_id="req_mut",
                ip_address="127.0.0.1",
            )

    # With FOR NO KEY UPDATE, FK FOR KEY SHARE on audit_events.actor_user_id cannot deadlock.
    await asyncio.gather(
        mutual_update(a_id, b_id, RoleName.FACULTY),
        mutual_update(b_id, a_id, RoleName.RESEARCHER),
    )

    async with factory() as db:
        ua = (await db.execute(select(User).where(User.id == a_id))).scalar_one()
        ub = (await db.execute(select(User).where(User.id == b_id))).scalar_one()
        assert ua.role_names == ["admin", "researcher"]
        assert ub.role_names == ["admin", "faculty"]


@pytest.mark.integration
async def test_cross_user_logout_cookie_does_not_spoof_audit(pg_env: Settings) -> None:
    app = create_app(pg_env)
    app.dependency_overrides[get_settings] = lambda: pg_env
    pw = "SpoofAuditPass!123"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ca:
        ra = await ca.post(
            "/api/v1/auth/register",
            json={"email": _uniq_email("spoof-a"), "password": pw, "full_name": "User A"},
        )
        tok_a = ra.json()["access_token"]
        uid_a = uuid.UUID(ra.json()["user"]["id"])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as cb:
        rb = await cb.post(
            "/api/v1/auth/register",
            json={"email": _uniq_email("spoof-b"), "password": pw, "full_name": "User B"},
        )
        uid_b = uuid.UUID(rb.json()["user"]["id"])
        rt_b = cb.cookies.get("nyvanta_refresh_token")
        assert rt_b

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ca:
        ca.cookies.set("nyvanta_refresh_token", rt_b)
        resp = await ca.post(
            "/api/v1/auth/logout",
            headers={"Origin": ORIGIN, "Authorization": f"Bearer {tok_a}"},
        )
        assert resp.status_code == 204

    factory = get_session_factory()
    async with factory() as db:
        # User B's refresh token MUST remain active!
        b_active = (
            await db.execute(
                select(func.count(RefreshToken.id)).where(
                    RefreshToken.user_id == uid_b,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        ).scalar_one()
        assert b_active == 1

        # Audit row MUST attribute to User A with outcome='denied', NEVER User B!
        row = (
            (
                await db.execute(
                    text(
                        "SELECT actor_user_id, tenant_id, outcome, details "
                        "FROM audit_events WHERE action='auth.logout' "
                        "AND actor_user_id IN (:ua, :ub) ORDER BY created_at DESC LIMIT 1"
                    ),
                    {"ua": uid_a, "ub": uid_b},
                )
            )
            .mappings()
            .one()
        )
        assert row["actor_user_id"] == uid_a
        assert row["tenant_id"] == uid_a
        assert row["outcome"] == "denied"
        assert row["details"]["reason"] == "refresh_cookie_user_mismatch"
