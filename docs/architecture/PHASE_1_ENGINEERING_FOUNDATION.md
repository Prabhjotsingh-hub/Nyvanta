# NYVANTA — Phase 1 Engineering Foundation

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase1` |
| **Last Updated** | 2026-12-26 |
| **Related Docs** | [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md), [DATA_MODEL.md](./DATA_MODEL.md), [API_SPECIFICATION.md](./API_SPECIFICATION.md), [PRODUCT_ROADMAP.md](../product/PRODUCT_ROADMAP.md) |

---

## 1. Implemented Architecture

Phase 1 delivers the reproducible engineering foundation for NYVANTA as a **modular monolith**:
- **Backend API (`backend/app`):** FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async `asyncpg` runtime, sync `psycopg` for Alembic) + structured JSON logging (`structlog` with secret redaction) + centralized error envelope matching [API_SPECIFICATION.md](./API_SPECIFICATION.md).
- **Database (`postgres`):** PostgreSQL 16 (`pgvector/pgvector:pg16`) with `vector` extension enabled via both init SQL and Alembic baseline migration `0001_enable_pgvector`.
- **Cache & Broker (`redis`):** Redis 7 (`redis:7-alpine`), logically separated by DB index (`0` cache/app, `1` Celery broker, `2` Celery result backend).
- **Background Worker (`worker`):** Celery 5.4 worker with JSON serialization, explicit soft/hard timeouts, autodiscovered tasks, and harmless `nyvanta.smoke.ping` task.
- **Frontend Shell (`frontend/`):** Next.js 15 App Router, React 19, TypeScript strict mode, Tailwind CSS, centralized `apiClient`, error/loading boundaries, and live backend health status panel.
- **CI (`.github/workflows/ci.yml`):** Automated jobs for Backend (Ruff, MyPy, Pytest), Frontend (`tsc`, ESLint, `next build`), and Docker Compose config validation.

---

## 2. Repository Structure

```text
.
├── .github/workflows/ci.yml
├── backend/
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/0001_enable_pgvector.py
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies/db.py
│   │   │   ├── routes/{health.py, system.py}
│   │   │   └── schemas.py
│   │   ├── core/{config.py, exceptions.py, logging.py}
│   │   ├── infrastructure/
│   │   │   ├── tasks/smoke.py
│   │   │   ├── celery_app.py
│   │   │   ├── database.py
│   │   │   └── redis.py
│   │   └── main.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── unit/{test_config.py, test_health.py, test_smoke_task.py}
│   │   └── integration/test_infrastructure.py
│   ├── alembic.ini
│   ├── Dockerfile
│   └── pyproject.toml
├── docs/                                # Phase 0 specifications (preserved) + this doc
├── frontend/
│   ├── app/{error.tsx, globals.css, layout.tsx, loading.tsx, page.tsx}
│   ├── components/{HealthPanel.tsx, StatusBadge.tsx}
│   ├── features/
│   ├── hooks/
│   ├── lib/{api-client.ts, types.ts}
│   ├── public/
│   ├── Dockerfile
│   ├── eslint.config.mjs
│   ├── next.config.ts
│   ├── package.json
│   ├── postcss.config.mjs
│   ├── tailwind.config.ts
│   └── tsconfig.json
├── infra/postgres/init/01-enable-pgvector.sql
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## 3. Architectural Decision: LangGraph Checkpoint Storage

Per Phase 0 [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md) and [DATA_MODEL.md](./DATA_MODEL.md), **LangGraph simulation checkpoints** (introduced in Phase 7) will be stored in **PostgreSQL 16** (using the official Postgres checkpointer tables managed separately from domain ORM tables) rather than Redis or an external service. This preserves PostgreSQL as the single durable source of truth and ensures checkpoints participate in standard backups and recovery.

---

## 4. Dependency & Security Decisions

- **Strict Origin Allowlist:** `CORS_ALLOWED_ORIGINS` rejects wildcard `*` at startup validation.
- **Unexposed Data Services:** `postgres` and `redis` attach only to the internal `nyvanta_net` Docker bridge network with no host port bindings by default.
- **Localhost-Only Dev Ports:** `api` binds `127.0.0.1:8000` and `frontend` binds `127.0.0.1:3000`.
- **Non-Root Containers:** Both backend and frontend Dockerfiles run as unprivileged users.
- **No Secrets in Health Endpoints:** `/health/live` and `/health/ready` return only sanitized status codes (`ok` / `error` / `connection_failed` / `timeout` / `pgvector_extension_missing`).

---

## 5. Commands Reference

### Environment Setup (PowerShell)
```powershell
Copy-Item .env.example .env
# Edit .env and replace CHANGE_ME_LOCAL_ONLY with a local password
```

### Docker Compose
```powershell
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs -f api worker
docker compose down
```

### Database Migrations (inside running `api` container)
```powershell
docker compose exec api alembic current
docker compose exec api alembic upgrade head
docker compose exec api alembic downgrade -1
```

### Backend Quality & Tests
```powershell
cd backend
ruff check app tests
ruff format --check app tests
mypy app
pytest -m "not integration"
# Integration tests (requires live PostgreSQL + Redis + Celery worker):
pytest -m integration
```

### Frontend Quality & Build
```powershell
cd frontend
npm install
npm run typecheck
npm run lint
npm run build
```

---

## 6. Known Limitations & Future Integration Points

- **No Domain Tables Yet:** Only the `pgvector` infrastructure migration exists; `users`, `roles`, `refresh_tokens`, `cases`, and `audit_events` arrive in **Phase 2**.
- **No Auth / AI / Ingestion Yet:** Deliberately deferred per Phase 1 prohibitions (Auth in Phase 2, Ingestion in Phase 3, Hybrid Search in Phase 4, RAG in Phase 5, Extraction in Phase 6, LangGraph Simulations in Phase 7).
- **Local Host Python Version:** Docker targets **Python 3.12**; host machines running newer Python (e.g., 3.15) may require Docker or a Python 3.12 virtualenv for compiled wheels (`asyncpg`, `pydantic-core`).
