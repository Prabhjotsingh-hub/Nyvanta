# NYVANTA — Product Roadmap (Phases 0–12)

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Execution Rule** | Sequential phase gates. Do **not** begin Phase *N+1* until Phase *N*'s Definition of Done (DoD) is met. |

---

## Overview

```mermaid
flowchart LR
    P0["P0: Spec & Design"] --> P1["P1: Repo & DevOps Foundation"]
    P1 --> P2["P2: Auth, RBAC & Data Model"]
    P2 --> P3["P3: Case & Async Ingestion"]
    P3 --> P4["P4: Legal Corpus & Hybrid Search"]
    P4 --> P5["P5: Grounded RAG & Citations"]
    P5 --> P6["P6: Structured Extraction"]
    P6 --> P7["P7: LangGraph Courtroom Sim"]
    P7 --> P8["P8: AI Eval & Trace Observability"]
    P8 --> P9["P9: Frontend Polish & Streaming UX"]
    P9 --> P10["P10: Security Hardening & MVP Release"]
    P10 --> P11["P11: Academic & HITL Features"]
    P11 --> P12["P12: Scale, HC Corpus & Release v1.x"]
```

---

## Phase 0 — Product Discovery, Requirements & Technical Specification *(Current)*
- **Objective:** Establish complete, consistent product, architectural, AI, data, security, and risk specifications before writing application code.
- **Scope:** Workspace inspection, competitor/legal-data research, all 12 specification documents under `docs/`, cross-document consistency check, independent architecture review.
- **Deliverables:** All 12 Markdown documents listed in [NYVANTA_PRD.md](./NYVANTA_PRD.md#10-related-specification-documents) + Phase 0 completion report.
- **Dependencies:** None.
- **Acceptance Criteria:** All 12 required docs exist, contain zero placeholders, cite verified sources, avoid fabricated metrics/law, and pass independent architecture review.
- **Testing Requirements:** Documentation cross-check (IDs, enums, paths, API prefixes, Mermaid syntax).
- **Definition of Done:** All acceptance criteria checked off and approved by project owner before starting Phase 1.

---

## Phase 1 — Repository, Environment & CI Foundation
- **Objective:** Create a reproducible monorepo skeleton (`backend/`, `frontend/`, `infra/`), tooling, and CI pipeline.
- **Scope:** Git init, `.gitignore`, `.env.example`, Docker Compose (`postgres` with `pgvector`, `redis`, `backend`, `worker`, `frontend`), FastAPI health endpoints, Next.js scaffold, `ruff`, `mypy`, `pytest`, GitHub Actions CI.
- **Deliverables:** Working `docker compose up`, `/health/live` & `/health/ready`, empty Alembic setup, passing CI workflow.
- **Dependencies:** Phase 0.
- **Acceptance Criteria:** Clean checkout boots locally in one command; CI runs lint, type-check, and smoke test successfully.
- **Testing Requirements:** Smoke tests for health endpoints and DB/Redis connectivity.
- **Definition of Done:** Green CI on `main`, documented local setup README.

---

## Phase 2 — Database Schema, Auth, RBAC & Audit Foundation
- **Objective:** Implement core relational schema, secure authentication, RBAC, tenant isolation, and audit logging.
- **Scope:** SQLAlchemy 2.0 models & Alembic migrations for `users`, `roles`, `user_roles`, `cases`, `audit_events`; Argon2id hashing; JWT access/refresh tokens; FastAPI auth dependencies; structured JSON logging with `request_id`.
- **Deliverables:** Auth & Users API (`/api/v1/auth/*`, `/api/v1/users/me`), RBAC guards, migration scripts, seed script for dev roles.
- **Dependencies:** Phase 1.
- **Acceptance Criteria:** All protected endpoints reject unauthenticated/unauthorized calls; cross-tenant access tests pass with 0 leaks; sensitive actions write `audit_events`.
- **Testing Requirements:** Unit tests for hashing/JWT/RBAC + integration tests against real PostgreSQL for isolation.
- **Definition of Done:** ≥ 85% coverage on auth/RBAC module, green CI.

---

## Phase 3 — Case Management & Asynchronous Document Ingestion
- **Objective:** Build secure document upload, immutable versioning, and idempotent Celery ingestion pipeline.
- **Scope:** `documents`, `document_versions`, `retrieval_chunks` schema; magic-byte/size validation; SHA-256 deduplication; local/S3-compatible object storage abstraction; PyMuPDF extractor + Tesseract OCR fallback; structure-aware chunker; Celery task state machine.
- **Deliverables:** Cases & Documents API (`/api/v1/cases/*`, `/api/v1/documents/*`), Celery worker tasks, ingestion status endpoint.
- **Dependencies:** Phase 2.
- **Acceptance Criteria:** Uploading PDF/DOCX/TXT validates, stores, queues, chunks, and records OCR confidence; re-running identical task is idempotent; corrupted/disguised files are rejected with standard error envelope.
- **Testing Requirements:** Unit tests for validators/chunker; integration tests for async pipeline using sample digital & scanned PDFs.
- **Definition of Done:** End-to-end upload → `indexed` status verified in Docker Compose.

---

## Phase 4 — Legal Corpus Ingestion & Hybrid Search
- **Objective:** Ingest a curated, provenance-tracked Indian legal corpus and build hybrid dense+lexical retrieval with reranking.
- **Scope:** `legal_sources` table; ingestion CLI for CC-BY-4.0 AWS Open Data Supreme Court subset + curated India Code statute snapshots (`IPC`/`CrPC`/`IEA` & `BNS`/`BNSS`/`BSA`); Sentence Transformers embedding service; `pgvector` HNSW index + `tsvector` GIN index; RRF fusion; cross-encoder reranker; metadata filtering (court, date, `legal_regime`).
- **Deliverables:** Corpus loader script, `/api/v1/search` endpoint, provenance metadata validation.
- **Dependencies:** Phase 3.
- **Acceptance Criteria:** All public records carry `source_name`, `source_url`, `license`, `retrieved_at`, `legal_regime`; hybrid search filters strictly by tenant + public visibility.
- **Testing Requirements:** Retrieval smoke tests comparing dense vs lexical vs hybrid RRF + mandatory cross-tenant isolation tests.
- **Definition of Done:** Search API p95 ≤ 600 ms on MVP corpus with verified provenance.

---

## Phase 5 — Provider-Independent LLM Layer & Grounded RAG
- **Objective:** Build source-grounded Q&A with streaming SSE, inline citations, citation verification, and abstention.
- **Scope:** `LLMProvider` abstraction (e.g., Gemini / OpenAI / Anthropic / local OpenAI-compatible); prompt version registry; grounded RAG pipeline; citation ID verifier; unsupported-claim flagging; abstention threshold; `messages` & `agent_executions` logging; rate limiting.
- **Deliverables:** `/api/v1/rag/query` (JSON + SSE streaming), prompt templates v1, citation verifier module.
- **Dependencies:** Phase 4.
- **Acceptance Criteria:** Answers cite valid chunk IDs belonging only to authorized sources; fabricated citation IDs are caught and stripped/flagged; insufficient context triggers explicit abstention; every call logs model, prompt version, tokens, latency, and cost.
- **Testing Requirements:** Unit tests for citation verifier + mocked LLM integration tests + live smoke test (opt-in flag).
- **Definition of Done:** End-to-end grounded RAG working with traceable execution logs.

---

## Phase 6 — Structured Case Extraction & Evidence Management
- **Objective:** Extract Pydantic-validated case facts, timelines, legal issues, cited provisions, and evidence items with source spans.
- **Scope:** `extracted_facts` and `evidence` tables; async Celery extraction workflow using structured outputs; regime consistency checker (e.g., incident date vs cited code); Evidence CRUD API.
- **Deliverables:** `/api/v1/cases/{id}/extract`, `/api/v1/cases/{id}/facts`, `/api/v1/cases/{id}/evidence`.
- **Dependencies:** Phase 5.
- **Acceptance Criteria:** Invalid LLM JSON outputs automatically trigger bounded validation retry; every extracted fact references source `document_version_id` and page/chunk span.
- **Testing Requirements:** Schema validation tests, retry/failure tests, sample extraction accuracy check against manually labeled moot fixtures.
- **Definition of Done:** Extraction pipeline persists traceable facts & evidence end-to-end.

---

## Phase 7 — Stateful Multi-Agent Courtroom Simulation (LangGraph)
- **Objective:** Implement checkpointed, reproducible courtroom simulations with specialized AI agents.
- **Scope:** `simulations` table + Postgres LangGraph checkpointer; graph nodes for Judge, Opposing Counsel, Grounding Checker, and Rubric Evaluator; turn lifecycle (opening → questioning → rebuttal → closing); SSE streaming; cancellation & resume from checkpoint; model/prompt version pinning.
- **Deliverables:** `/api/v1/simulations/*` APIs, LangGraph state schema & compiled graph, rubric scoring JSON schema.
- **Dependencies:** Phase 5, Phase 6.
- **Acceptance Criteria:** Simulations survive worker restart and resume from last checkpoint; max-turn/token guardrails prevent runaway loops; every node records an `AgentExecution` row.
- **Testing Requirements:** Graph transition unit tests, checkpoint resume integration test, guardrail tests.
- **Definition of Done:** Complete multi-turn simulation runs reproducibly with rubric scorecard and full trace.

---

## Phase 8 — AI Evaluation Framework & Observability
- **Objective:** Build objective, repeatable AI quality benchmarking and cost/latency telemetry.
- **Scope:** `evaluation_results` table; curated starter golden dataset (human-reviewed legal Q&A, dual-regime queries, extraction fixtures); CLI runner computing `Precision@K`, `Recall@K`, citation correctness, answer correctness, unsupported claims, extraction F1, latency, and cost per task; Markdown/JSON report export.
- **Deliverables:** `eval/` runner CLI, versioned golden dataset v1, baseline benchmark report.
- **Dependencies:** Phase 5, Phase 6, Phase 7.
- **Acceptance Criteria:** Benchmark runs cleanly from CLI, stores results in DB, and clearly distinguishes measured metrics from proposed targets.
- **Testing Requirements:** Unit tests for metric calculations with deterministic fixtures.
- **Definition of Done:** First documented baseline evaluation report produced from actual measured runs.

---

## Phase 9 — Frontend Application & Streaming UX
- **Objective:** Deliver a polished, responsive, accessible Next.js + TypeScript + Tailwind UI covering all MVP workflows.
- **Scope:** Auth pages, Dashboard, Case workspace, Upload & ingestion status, Structured Facts & Evidence view, Hybrid Search & RAG chat with inline citation drawer, Courtroom Simulation arena (SSE streaming), Simulation history & Trace inspector, Educational disclaimers & attribution banners.
- **Deliverables:** Production-built Next.js frontend wired strictly to `/api/v1/*` via typed API client.
- **Dependencies:** Phases 2–7.
- **Acceptance Criteria:** Zero TypeScript errors, clean responsive layout, graceful loading/error/empty states, clickable citation inspection showing provenance.
- **Testing Requirements:** Component unit tests + key E2E user journey checks (Playwright).
- **Definition of Done:** Complete student/researcher workflow executable exclusively via the browser UI.

---

## Phase 10 — Security Hardening, Performance Verification & MVP Release
- **Objective:** Harden platform security, verify NFRs, and tag the `v0.1.0-mvp` portfolio release.
- **Scope:** Prompt-injection test suite, upload fuzzing checks, rate-limit verification, dependency vulnerability audit, load testing on search/API endpoints, backup/restore drill, runbook & deployment docs.
- **Deliverables:** Security test report, load-test summary, deployment guide, tagged MVP release.
- **Dependencies:** Phases 8, 9.
- **Acceptance Criteria:** Zero critical/high security findings; all MVP acceptance criteria and CI gates green; backup/restore verified.
- **Testing Requirements:** Security regression tests, basic load test (50 concurrent users baseline).
- **Definition of Done:** Reproducible MVP release with documented measured benchmarks (no fabricated numbers).

---

## Phase 11 — Academic Collaboration & Human-in-the-Loop Workflows
- **Objective:** Unlock faculty cohort workflows and human verification of AI extractions.
- **Scope:** Shared faculty template cases, student submission review & qualitative annotations, inline editing/verification of `extracted_facts` (`human_verified`), side-by-side PDF citation highlighting, admin governance dashboard UI, CI evaluation regression gates.
- **Deliverables:** Faculty review UI, HITL fact-verification API/UI, Admin operations console.
- **Dependencies:** Phase 10.
- **Acceptance Criteria:** Faculty can only inspect assigned cohort runs; human edits preserve AI originals for auditability.
- **Testing Requirements:** Cohort RBAC integration tests, UI tests for PDF highlight sync.
- **Definition of Done:** Academic workflow tested end-to-end with demo cohort fixtures.

---

## Phase 12 — Corpus Expansion, Scale Optimization & Post-MVP Enhancements
- **Objective:** Expand Indian legal coverage (High Courts, broader statutes) and optimize retrieval/cost at scale.
- **Scope:** AWS Open Data High Court subset ingestion, verified IPC/CrPC/IEA ↔ BNS/BNSS/BSA cross-walk table, caching optimizations (embedding/query caches in Redis), model benchmarking across providers, optional voice mode spike / citation graph exploration.
- **Deliverables:** Expanded corpus pipeline, comparative model benchmark report, `v1.0` architecture review.
- **Dependencies:** Phase 11.
- **Acceptance Criteria:** Retrieval latency stays within target after corpus growth; cross-walk citations verified against official Act text.
- **Testing Requirements:** Scale retrieval benchmarks + updated golden evaluation suite.
- **Definition of Done:** Updated evaluation report confirming no quality regression at larger corpus size.
