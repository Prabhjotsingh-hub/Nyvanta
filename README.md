# NYVANTA — AI-Powered Legal Intelligence & Case Analysis Platform

**NYVANTA** is an industry-level flagship engineering platform for Indian legal education, source-grounded case analysis, and AI-powered courtroom simulation.

> **Disclaimer:** NYVANTA is an **educational, research, and experimentation platform**. It does **not** provide legal advice or replace qualified legal professionals.

## Current Status

- **Phase 0:** Product discovery, requirements, and technical specifications complete ([`docs/`](./docs/)).
- **Phase 1:** Repository, Docker Compose, FastAPI backend, Celery worker, Next.js frontend shell, and CI foundation.

## Local Development Ports

| Service | Host Port | Exposure |
| :--- | :---: | :--- |
| Frontend (Next.js) | `http://localhost:3000` | `127.0.0.1` only |
| Backend API (FastAPI) | `http://localhost:8000` | `127.0.0.1` only |
| API OpenAPI Docs | `http://localhost:8000/docs` | `127.0.0.1` only (non-production) |
| PostgreSQL 16 + pgvector | Internal (`5432`) | Docker network only |
| Redis 7 | Internal (`6379`) | Docker network only |

## Quick Start (Windows PowerShell)

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
# Edit .env and replace CHANGE_ME_LOCAL_ONLY with a local password
```

### 2. Start Stack with Docker Compose
```powershell
docker compose up --build -d
docker compose ps
```

### 3. Run Database Migrations
```powershell
docker compose exec api alembic upgrade head
```

### 4. Verify Endpoints
- Liveness: `http://localhost:8000/health/live`
- Readiness: `http://localhost:8000/health/ready`
- System Info: `http://localhost:8000/api/v1/system/info`
- Frontend Dashboard: `http://localhost:3000`

### 5. Run Tests & Checks
```powershell
# Backend (inside backend/ with Python 3.12 env or inside api container)
ruff check app tests
ruff format --check app tests
mypy app
pytest -m "not integration"

# Frontend (inside frontend/)
npm install
npm run typecheck
npm run lint
npm run build
```

## Documentation Index

- [PRD](./docs/product/NYVANTA_PRD.md)
- [User Personas & RBAC](./docs/product/USER_PERSONAS.md)
- [MVP Scope](./docs/product/MVP_SCOPE.md)
- [Competitor Analysis](./docs/product/COMPETITOR_ANALYSIS.md)
- [Legal Data Strategy (India)](./docs/product/LEGAL_DATA_STRATEGY.md)
- [Roadmap (Phases 0–12)](./docs/product/PRODUCT_ROADMAP.md)
- [System Architecture](./docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Phase 1 Engineering Foundation](./docs/architecture/PHASE_1_ENGINEERING_FOUNDATION.md)
- [Data Model](./docs/architecture/DATA_MODEL.md)
- [API Specification](./docs/architecture/API_SPECIFICATION.md)
- [AI Strategy & Evaluation](./docs/ai/AI_STRATEGY.md)
- [Security & Privacy](./docs/security/SECURITY_AND_PRIVACY.md)
- [Risk Register](./docs/architecture/RISK_REGISTER.md)
