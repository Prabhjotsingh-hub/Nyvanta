# NYVANTA — Phase 1.2 Transitive PostCSS Security Remediation

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.2-phase1.2` |
| **Last Updated** | 2026-12-26 |
| **Scope** | Resolve nested transitive `postcss@8.4.31` advisories under `next@15.5.31` without upgrading to Next.js 16 |
| **Related Docs** | [PHASE_1_1_SECURITY_REMEDIATION.md](./PHASE_1_1_SECURITY_REMEDIATION.md), [PHASE_1_ENGINEERING_FOUNDATION.md](./PHASE_1_ENGINEERING_FOUNDATION.md) |

---

## 1. Dependency Tree Inspection

Before remediation (`npm explain postcss`, `npm ls postcss`, `npm audit --json`):

```text
nyvanta-frontend@0.1.0
+-- autoprefixer@10.7.1
| `-- postcss@8.5.35 deduped
+-- next@15.5.31
| `-- postcss@8.4.31         <-- ONLY vulnerable instance (node_modules/next/node_modules/postcss)
+-- postcss@8.5.35
`-- tailwindcss@3.4.19
  +-- postcss-import@15.1.0 -> postcss@8.5.35 deduped
  +-- postcss-js@4.1.0 -> postcss@8.5.35 deduped
  +-- postcss-load-config@6.0.1 -> postcss@8.5.35 deduped
  +-- postcss-nested@6.2.0 -> postcss@8.5.35 deduped
  `-- postcss@8.5.35 deduped
```

All other PostCSS consumers were already cleanly deduped on `postcss@8.5.35`.

---

## 2. Affected PostCSS Advisories & Minimum Patched Version

From `npm audit --json` on `node_modules/next/node_modules/postcss` (`8.4.31`):

| Advisory | Severity | Affected Range | Summary |
| :--- | :---: | :---: | :--- |
| `GHSA-qx2v-qp2m-jg93` | Moderate | `<8.5.10` | XSS via unescaped `</style>` in CSS stringify output |
| `GHSA-6g55-p6wh-862q` | High | `<=8.5.11` | Arbitrary file read / info disclosure via `sourceMappingURL` |
| `GHSA-r28c-9q8g-f849` | High | `<=8.5.17` | Path traversal in previous source map auto-loading |
| `GHSA-fxqj-rqcc-2cmp` | Moderate | `<=8.5.22` | Incomplete fix for `GHSA-6g55-p6wh-862q` when `from` is unset |

- **Minimum patched version:** **`postcss@8.5.23`** (verified present on npm registry).

---

## 3. Scoped Override Applied

Added to `frontend/package.json`:

```json
"overrides": {
  "next": {
    "postcss": "8.5.23"
  }
}
```

### Compatibility Assessment
- Scoped strictly to `next`'s nested `postcss` dependency (leaving `autoprefixer`, `tailwindcss`, and its plugins untouched on `postcss@8.5.35`).
- Semver-compatible minor update (`8.4.31` → `8.5.23`) within PostCSS `8.x`.
- Regenerated `frontend/package-lock.json` via `npm install --no-audit --no-fund` (`changed 1 package`, exit `0`).
- Also added `"next-env.d.ts"` to `ignores` in `frontend/eslint.config.mjs` to exclude the Next.js `15.5.31` auto-generated (and `.gitignore`d) triple-slash reference file from ESLint scanning.

---

## 4. Verification Results

### PostCSS Tree After Override (`npm ls postcss`)
```text
nyvanta-frontend@0.1.0
+-- autoprefixer@10.7.1
| `-- postcss@8.5.35 deduped
+-- next@15.5.31
| `-- postcss@8.5.23 overridden
+-- postcss@8.5.35
`-- tailwindcss@3.4.19
  +-- postcss-import@15.1.0 -> postcss@8.5.35 deduped
  +-- postcss-js@4.1.0 -> postcss@8.5.35 deduped
  +-- postcss-load-config@6.0.1 -> postcss@8.5.35 deduped
  +-- postcss-nested@6.2.0 -> postcss@8.5.35 deduped
  `-- postcss@8.5.35 deduped
```

### Audits & Frontend Checks
- `npm ci --no-audit --no-fund` → exit `0` (`added 355 packages`).
- `npm audit` → **`found 0 vulnerabilities`**, exit `0`.
- `npm audit --omit=dev` → **`found 0 vulnerabilities`**, exit `0`.
- `npm run typecheck` (`tsc --noEmit`) → exit `0`.
- `npm run lint` (`eslint .`) → initially exit `1` due to generated `next-env.d.ts`; after adding `next-env.d.ts` to `eslint.config.mjs` ignores, exit `0`.
- `npm run build` (`next build`) → exit `0` (`Next.js 15.5.31`, `/` prerendered: `1.95 kB` / `105 kB First Load JS`).

### Docker Compose Verification
- `docker compose --env-file .env.example up --build -d frontend` → exit `0` (`npm ci` inside container also reported **`found 0 vulnerabilities`**).
- All 5 services confirmed `healthy` via `docker compose --env-file .env.example ps`:
  - `nyvanta-postgres-1`, `nyvanta-redis-1`, `nyvanta-api-1`, `nyvanta-worker-1`, `nyvanta-frontend-1`.
- HTTP probes:
  - `GET http://127.0.0.1:3000/` → `HTTP=200`
  - `GET http://127.0.0.1:8000/health/live` → `HTTP=200`
  - `GET http://127.0.0.1:8000/health/ready` → `HTTP=200` (`postgres: ok`, `redis: ok`)

---

## 5. Remaining Notes

- Next.js remains on `15.5.31` (no breaking jump to `16.x`). When upgrading to Next.js `16.x` in a future phase, re-evaluate and remove this `overrides.next.postcss` entry once the upstream pin is `>=8.5.23`.
- No advisories were suppressed; `npm audit` reflects the real lockfile state.
- `eslint@9.39.5` prints a deprecation notice during `npm ci` (non-blocking dev tool notice; monitor in future maintenance).
