# NYVANTA — Phase 2: Database Schema, Authentication, RBAC & Audit Foundation

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.2.0-phase2` |
| **Last Updated** | 2026-12-26 |
| **Status** | Implemented & Verified |
| **Related Docs** | [DATA_MODEL.md](./DATA_MODEL.md), [API_SPECIFICATION.md](./API_SPECIFICATION.md), [SECURITY_AND_PRIVACY.md](../security/SECURITY_AND_PRIVACY.md), [USER_PERSONAS.md](../product/USER_PERSONAS.md) |

---

## 1. Database Schema & Migrations

Migration identifier: **`0002_auth_rbac_audit`** (revises `0001_enable_pgvector`).

### Tables Added
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `users` | Account identity, Argon2id hash, single-user `tenant_id`, `token_version` | Unique `email` (`email = lower(email)` CHECK), `char_length(full_name) >= 1`, `token_version >= 1`, index on `tenant_id`. |
| `roles` | Canonical RBAC roles seeded deterministically | Unique `name` (`IN ('student', 'faculty', 'researcher', 'admin')`). |
| `user_roles` | Many-to-many role assignments with assigner audit metadata | PK `(user_id, role_id)`, FK `user_id` (`CASCADE`), FK `role_id` (`RESTRICT`), FK `assigned_by` (`SET NULL`). |
| `refresh_tokens` | SHA-256 hashed opaque refresh tokens with family tracking | Unique `token_hash` (`len = 64`), indexes on `family_id`, `(user_id, revoked_at)`, `(family_id, revoked_at)`, `expires_at`. |
| `audit_events` | Append-only security audit log | CHECK `outcome IN ('success', 'denied', 'error')`, indexes on `created_at DESC`, `(actor_user_id, created_at)`, `(action, created_at)`, `(tenant_id, created_at)`, **PostgreSQL trigger `trg_audit_events_immutable` blocking `UPDATE` and `DELETE`**. |

### Material Addition vs. Phase 0 Draft
- Added `users.token_version` (integer, default `1`, server default `1`) to allow **instant server-side invalidation** of existing short-lived JWT access tokens on password change or role changes without storing a JWT deny-list in Redis.

### Migration Verification
- `alembic upgrade head` (`0001_enable_pgvector` → `0002_auth_rbac_audit`) — exit `0`.
- `alembic downgrade -1` (`0002_auth_rbac_audit` → `0001_enable_pgvector`) — exit `0`.
- `alembic upgrade head` (`0002_auth_rbac_audit (head)`) — exit `0`.

---

## 2. Authentication & Token Strategy

| Concern | Implementation |
| :--- | :--- |
| **Password Hashing** | `argon2-cffi` **Argon2id** (`time_cost=3`, `memory_cost=65536`, `parallelism=4`). Opportunistic rehash on login. Dummy verification executed for unknown emails to equalize timing. |
| **Password Policy** | 12–128 characters (Pydantic v2 validation on register & password change). |
| **Access Token (JWT)** | Short-lived **HS256** JWT (default **15 min**). Claims: `sub`, `tenant_id`, `roles`, `token_version`, `type="access"`, `jti`, `iss`, `aud`, `iat`, `exp`. Verified strictly on signature, algorithm, issuer, audience, expiry, `type`, `is_active`, and live DB `token_version`. |
| **Access Token Storage (Frontend)** | Kept **in React memory only** (`useState` inside `AuthProvider`). Never stored in `localStorage` or `sessionStorage`. |
| **Refresh Token** | 384-bit CSPRNG opaque token (`secrets.token_urlsafe(48)`). Stored as **SHA-256 hex digest** in `refresh_tokens`. Default **7 days** TTL. |
| **Refresh Cookie Delivery** | `HttpOnly`, `SameSite=Lax`, `Path=/api/v1/auth`, `Secure` (defaults `true` in `Settings`; set `COOKIE_SECURE=false` only in plain-HTTP local dev). |
| **Rotation & Reuse Detection** | `SELECT ... FOR UPDATE` row lock prevents concurrent double-rotation races. Re-presenting any already-revoked token immediately revokes the **entire `family_id`** and logs `auth.refresh.reuse_detected`. |
| **CSRF Protection** | Cookie-authenticated endpoints (`/auth/refresh`, `/auth/logout`) enforce **both** explicit `Origin`/`Referer` allowlist validation AND double-submit `X-CSRF-Token` matching `nyvanta_csrf_token` cookie via `hmac.compare_digest`. |
| **Rate Limiting & Lockout** | Redis-backed fixed-window counters (`INCR` + `EXPIRE`): register (10/15m/IP), login (15/15m/IP + **5 failed attempts/15m/email lockout**), refresh (30/5m/IP), change-password (5/15m/user). Returns `429 RATE_LIMITED` with `Retry-After` header. Fails closed (`503`) if Redis is unavailable. |
| **Session Invalidation** | Logout revokes the token family; password change and role updates increment `token_version` (password change also revokes **all** refresh tokens for the user). |

---

## 3. RBAC Permissions Matrix

Enforced server-side via centralized `require_permission(Permission.*)` FastAPI dependencies (`deny-by-default`). Public registration strictly assigns **`student`** (`extra="forbid"` rejects any client-supplied `roles` or `tenant_id`).

| Permission | `student` | `faculty` | `researcher` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| `corpus:read` | ✅ | ✅ | ✅ | ✅ |
| `own_resources:read/write/delete` | ✅ | ✅ | ✅ | ✅ |
| `trace:summary:read` | ✅ | ✅ | ✅ | ✅ |
| `trace:full:read` | ❌ | ✅ | ✅ | ✅ |
| `cohort:template:manage` *(Phase 11)* | ❌ | ✅ | ❌ | ✅ |
| `cohort:submission:review` *(Phase 11)* | ❌ | ✅ | ❌ | ❌ |
| `admin:users:read` | ❌ | ❌ | ❌ | ✅ |
| `admin:roles:manage` | ❌ | ❌ | ❌ | ✅ |
| `admin:audit:read` | ❌ | ❌ | ❌ | ✅ |
| `admin:evaluations:read` | ❌ | ❌ | ❌ | ✅ |
| `admin:corpus:ingest` | ❌ | ❌ | ❌ | ✅ |
| `admin:metrics:read` | ❌ | ❌ | ❌ | ✅ |

---

## 4. Ownership Isolation

- Single-user workspace model: on registration, `user.tenant_id = user.id`.
- Reusable helpers in `backend/app/auth/ownership.py` (`is_same_tenant`, `ensure_tenant_ownership`, `ensure_owner_or_admin`) enforce strict cross-tenant denial (defaulting to `404 NOT_FOUND` to avoid IDOR resource enumeration, or explicit `403 FORBIDDEN`).
- Retrieval invariant preserved for Phases 3–4: future `retrieval_chunks` queries must always inject `owner_scope = 'public' OR tenant_id = :current_tenant_id`.

---

## 5. Audit Logging Architecture

- Service: `backend/app/audit/service.py` — exposes **only** `record_audit_event(...)` and `list_audit_events(...)` (no update/delete helpers).
- Automatic recursive secret redaction on `details` JSONB using `SENSITIVE_KEYS` from `app/core/logging.py`.
- Database trigger `trg_audit_events_immutable` raises an exception on any `UPDATE` or `DELETE` attempt against `audit_events`.
- Events recorded: `auth.register`, `auth.register.duplicate`, `auth.login.success`, `auth.login.failed`, `auth.refresh.rotated`, `auth.refresh.failed`, `auth.refresh.expired`, `auth.refresh.reuse_detected`, `auth.logout`, `auth.password_changed`, `auth.password_change.failed`, `access.denied`, `admin.role_changed`.
- Retention note: plan scheduled archive/purge for entries older than 12–24 months in production operations (see [DATA_MODEL.md](./DATA_MODEL.md#4-storage-sizing--pruning-policy-post-mvp-operations)).

---

## 6. Implemented API Endpoints

| Method | Path | Auth / Permission | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public (rate-limited) | `201 Created`; assigns `student` only; sets cookies. |
| `POST` | `/api/v1/auth/login` | Public (rate-limited + lockout) | `200 OK`; generic `401` on invalid credentials. |
| `POST` | `/api/v1/auth/refresh` | Refresh cookie + CSRF + Origin | `200 OK`; atomic rotation & family reuse detection. |
| `POST` | `/api/v1/auth/logout` | Refresh cookie + CSRF + Origin | `204 No Content`; revokes token family & clears cookies. |
| `POST` | `/api/v1/auth/change-password` | Bearer JWT (rate-limited) | `200 OK`; invalidates all access & refresh tokens. |
| `GET` | `/api/v1/users/me` | Bearer JWT | `200 OK`; safe user profile + resolved permissions. |
| `GET` | `/api/v1/admin/users` | `admin:users:read` | Paginated user listing. |
| `GET` | `/api/v1/admin/users/{user_id}` | `admin:users:read` | Single user metadata lookup. |
| `PATCH` | `/api/v1/admin/users/{user_id}/roles` | `admin:roles:manage` | Replaces roles; guards sole admin; bumps `token_version`. |
| `GET` | `/api/v1/admin/audit-events` | `admin:audit:read` | Paginated, filterable immutable audit log. |

---

## 7. Frontend Routes Added

- `/login` — Email/password sign-in with validation, loading, and error states.
- `/register` — Student registration (min 12-char password, confirmation, validation).
- `/dashboard` — Protected route displaying user profile, roles, resolved permissions, `tenant_id`, and password change form.
- `/admin` — Role-guarded admin console (`admin` role) for viewing users, updating RBAC roles, and inspecting recent audit events.
- `AppHeader` + `AuthProvider` + `ProtectedRoute` — in-memory access token management and clean session hydration/sign-out.
- Phase 1.2 PostCSS override (`overrides.next.postcss = "8.5.23"`) preserved untouched (`npm audit` and `npm audit --omit=dev` both `0 vulnerabilities`).

---

## 8. Verification Summary

- **Ruff lint & format:** `All checks passed!`, `49 files already formatted`.
- **MyPy strict (`app`):** `Success: no issues found in 36 source files`.
- **Backend unit tests (`pytest -m 'not integration'`):** `34 passed`.
- **Backend live integration tests (`pytest -m integration`):** `7 passed` (PostgreSQL 16 + `pgvector`, Redis 7, Celery roundtrip, auth/refresh/reuse/logout/pw-change/RBAC/audit trigger/rate-limit 429).
- **Frontend checks:** `npm audit` (0 vulns), `npm audit --omit=dev` (0 vulns), `tsc --noEmit` (exit 0), `eslint .` (exit 0), `next build` (exit 0, all 8 static routes built).
- **Docker Compose:** All 5 services `healthy`; `/`, `/login`, `/register`, `/health/live`, `/health/ready` all return `HTTP 200`.

---

## 9. Security Review Fixes Applied & Remaining Limitations

### Resolved After Independent Security Review
- **HIGH — Event-loop blocking Argon2id:** Offloaded `hash_password`, `verify_password`, and dummy verification to `asyncio.to_thread()` bounded by `asyncio.Semaphore(4)`.
- **MEDIUM — Unbounded `X-Request-ID`:** Validated strictly against `^[A-Za-z0-9_.-]{1,64}$` before storing in `audit_events.request_id` (`VARCHAR(128)`).
- **MEDIUM — Dropped cookie clear on `/auth/refresh` error:** Returned explicit `JSONResponse` with `_clear_auth_cookies()` applied on invalid/expired/reused refresh tokens.
- **MEDIUM — Production config hardening:** Enforced non-placeholder `JWT_SECRET_KEY`, `COOKIE_SECURE=true`, `DEBUG=false`, `AUTH_RATE_LIMIT_ENABLED=true`, and `https://` CORS origins in `staging`/`production`.
- **MEDIUM — Sole-admin TOCTOU race:** Locked the `admin` `Role` row with `FOR UPDATE` and filtered `User.is_active.is_(True)`.
- **MEDIUM — `TRUNCATE` audit trigger:** Added statement-level `trg_audit_events_no_truncate` trigger blocking `TRUNCATE` on `audit_events`.
- **MEDIUM — `record_failed_login_attempt` missing TTL recovery:** Added `ttl < 0` recovery matching `enforce_rate_limit()`.
- **MEDIUM — Security headers & OpenAPI exposure:** Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on `/api/v1/auth/*` and `/api/v1/users/me`, and disabled `/openapi.json` in `production`; added security headers in `frontend/next.config.ts`.
- **MEDIUM — `IntegrityError` misreporting & blank passwords/names:** Checked `ix_users_email` explicitly before returning `409`; rejected blank/whitespace-only `full_name` and `password`.
- **MEDIUM — Reuse-detection access JWT invalidation:** Bumped `user.token_version` upon refresh-token reuse detection.
- **LOW — Additional polish:** Rejected `bool` as `token_version` claim, typed admin audit `outcome` query param as `Literal`, used exact CSRF cookie parsing + `clearSession()` after password change in the frontend.

### Remaining Limitations & Post-Phase-2 Follow-ups
1. **Duplicate-Email Registration Enumeration:** `POST /api/v1/auth/register` returns `409 Conflict` for existing emails (explicitly aligned with duplicate-registration testing & UX clarity). For public production launch, consider email verification + generic confirmation flow.
2. **Proxy IP Handling:** `get_client_ip` reads `request.client.host` directly to prevent spoofed `X-Forwarded-For` headers. When deployed behind a trusted reverse proxy/ALB, configure Uvicorn `--proxy-headers` with an explicit `--forwarded-allow-ips` allowlist.
3. **Bootstrap Admin Creation:** No default hardcoded admin password exists (intentional security posture). Admin accounts are promoted via controlled DB bootstrap/CLI script.
4. **DB Role Privilege Separation:** Audit immutability is enforced via app layer + PostgreSQL triggers (`UPDATE`/`DELETE`/`TRUNCATE`); pair with a non-owner runtime DB role lacking DDL/mutation privileges in Phase 10 production hardening.
5. **Email Verification, Password Reset & CSP:** Not in Phase 2 scope; add CSP header tuning alongside streaming UX in Phase 9/10 and SMTP verification before public launch.
6. **Refresh-token purge & logout access-JWT denylist:** Add a scheduled cleanup task for expired `refresh_tokens`; access JWTs minted before `logout` expire naturally within 15 min (or add Redis `jti` denylist in Phase 10 if immediate logout revocation of access JWTs is required).
7. **Deployment Topology (CSRF Cookie Visibility):** The current double-submit CSRF flow assumes frontend and API share a host/origin (e.g., `localhost:3000` / `localhost:8000` or same-origin reverse proxy `/api`). On **split-subdomain** production deployments (`app.example.com` vs. `api.example.com`), `document.cookie` cannot read a host-only API CSRF cookie — route `/api/*` through a same-origin proxy/rewrite or return the CSRF token via response header/JSON body.

---

## 10. Phase 2.1 Adversarial Security Remediation Record

Following the independent adversarial audit (**REJECT — FIXES REQUIRED**: 3 HIGH, 6 MEDIUM, 6 LOW), all 15 findings were remediated without modifying already-applied migrations or disabling React Strict Mode.

### Schema Migration Added
- **`0003_p2_1_security_hardening`** (revises `0002_auth_rbac_audit`, 28 chars to fit `alembic_version VARCHAR(32)`): adds `refresh_tokens.revoked_reason VARCHAR(32) NULL` with backfill and CHECK constraint `('rotated', 'logout', 'expired', 'password_change', 'role_change', 'reuse_detected', 'inactive_user')`.
- Verified `upgrade head` → `downgrade -1` → `upgrade head` (`0003_p2_1_security_hardening (head)`).

### Summary of Fixes
| Severity | Finding | Remediation Implemented |
| :--- | :--- | :--- |
| **HIGH** | `READ COMMITTED` refresh vs. password-change / logout race | Strict total lock order across all auth mutations: `roles('admin')` → `users` (`FOR UPDATE`) → `refresh_tokens` / `user_roles`. |
| **HIGH** | Concurrent `update_user_roles` race & non-atomic `token_version += 1` | Locked target `User` `FOR UPDATE`, replaced roles via explicit SQL `DELETE` + `INSERT`, read authoritative `previous_roles` post-lock, and used atomic SQL `token_version = token_version + 1`. |
| **HIGH** | `AuthProvider` double-refresh under `reactStrictMode: true` | Added single-flight `refreshInFlightRef` promise deduplication + monotonic `sessionGenerationRef` guard (Strict Mode remains enabled). |
| **MEDIUM** | Expired / logged-out replay triggering theft & global `token_version` bump | Added `revoked_reason`; only replay of a genuinely `rotated` token triggers family revocation + global `token_version` bump. |
| **MEDIUM** | Sole-admin guard blocking inactive admin demotion | Added `target.is_active` check before enforcing sole-active-admin count. |
| **MEDIUM** | Incomplete secret redaction in audit/logs | Added shared recursive `redact_value()` in `app/core/logging.py` handling nested dicts, lists, tuples, and depth limit, reused by `audit/service.py`. |
| **MEDIUM** | `/auth/logout` CSRF desync leaving server session active | Preserved `Origin` check + accepts **either** valid double-submit CSRF token **or** valid Bearer access JWT; frontend no longer falsely clears state when server logout rejects. |
| **MEDIUM** | Admin self-role update causing `401` & stale UI state | Added button `disabled` state while patching; refreshes in-memory JWT via `refreshSession()` when keeping `admin`, or clears session and redirects cleanly to `/login?reason=role_changed` on self-demotion. |
| **MEDIUM** | Overly broad `IntegrityError` string match on registration | Replaced with exact PostgreSQL SQLSTATE `23505` + constraint name (`ix_users_email` / `users_email_key`) matcher. |
| **LOW (1–12)** | IPv6 zone IDs, naive timestamps, admin `no-store`, `resource_id` truncation, `decodeURIComponent` guard, split-subdomain note, unused `logout` param, role-map `KeyError` guard, `tenant_id` on refresh/logout audit events, non-empty string `jti`, duplicate-email pre-check before Argon2id, dashboard single redirect & login notice banner | All 12 fixed across backend routes/services/security and frontend `api-client`/`dashboard`/`login` pages. |

### Verification Outputs (Phase 2.1 — Final)
- **Ruff:** `All checks passed!`, `49 files already formatted`.
- **MyPy strict (`app`):** `Success: no issues found in 36 source files`.
- **Alembic `0003` roundtrip:** `upgrade head` → `downgrade -1` → `upgrade head` → `0003_p2_1_security_hardening (head)`.
- **Backend unit tests:** `38 passed, 15 deselected in 3.17s`.
- **Backend live integration tests:** `15 passed, 38 deselected in 15.54s` (0 warnings).
- **Concurrency test repeats:** Run 1: `9 passed in 6.80s`; Run 2: `9 passed in 7.59s` (includes 2-admin concurrent mutual role update deadlock test & cross-user logout cookie audit-attribution test).
- **Frontend:** `node --test tests/auth-single-flight.test.mjs` (`5/5 pass`), `npm audit` (`0 vulnerabilities`), `npm audit --omit=dev` (`0 vulnerabilities`), `tsc --noEmit` (exit 0), `eslint .` (exit 0), `next build` (exit 0, 8 static routes).

### Final Re-Audit Fixes Applied
1. **Cross-user logout cookie audit spoofing:** `logout_session` locks and attributes strictly to `actor_user_id` when cookie owner differs from Bearer caller, logging `outcome='denied'`, `reason='refresh_cookie_user_mismatch'` without touching victim session.
2. **2-admin concurrent mutual-update deadlock:** `_lock_user` now uses PostgreSQL `FOR NO KEY UPDATE` (`with_for_update(key_share=True)`), verified compatible with FK `FOR KEY SHARE` taken on `audit_events(actor_user_id)` and covered by a live 2-admin concurrent test.
3. **Stale single-flight promise join across session transitions:** `login`, `register`, `logout`, and `clearSession` clear `refreshInFlightRef.current = null`, and `finally` guards clearing with `if (refreshInFlightRef.current === promise)`; `admin/page.tsx` avoids duplicate `loadData()` fetch on self-update and navigates before `clearSession()`.

### Remaining Trade-offs / Accepted Limitations
- Pre-check for duplicate email in `register_user` trades a timing delta against avoiding Argon2id semaphore saturation on duplicate retries (accepted because `/register` already explicitly returns `409` on duplicate email).
- Not yet production-certified pending Phase 9/10 hardening: non-owner runtime DB role for `audit_events`, CSP headers, reverse-proxy CIDR allowlist, email verification/reset, scheduled `refresh_tokens` purge, and CI PostgreSQL/Redis service containers.
