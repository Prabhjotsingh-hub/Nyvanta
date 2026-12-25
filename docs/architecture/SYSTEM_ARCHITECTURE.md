# NYVANTA — System Architecture Specification

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Architecture Style** | **Modular Monolith** (FastAPI API + Celery Async Worker + Next.js Frontend) |
| **Related Docs** | [DATA_MODEL.md](./DATA_MODEL.md), [API_SPECIFICATION.md](./API_SPECIFICATION.md), [AI_STRATEGY.md](../ai/AI_STRATEGY.md), [SECURITY_AND_PRIVACY.md](../security/SECURITY_AND_PRIVACY.md) |

---

## 1. Architectural Philosophy & Modular Monolith Decision

NYVANTA deliberately adopts a **modular monolith** over microservices.

- **Why NOT microservices in Phases 0–12:** Separate services would introduce distributed transactions, network serialization overhead, multi-repo deployment drift, and operational complexity (service mesh, Kafka, dedicated vector DB cluster) with zero proven scale bottleneck.
- **How modularity is enforced:** The FastAPI backend is organized into strict **domain modules** (`auth`, `cases`, `documents`, `corpus`, `retrieval`, `rag`, `extraction`, `simulations`, `evaluation`, `audit`, `llm_gateway`). Cross-module communication happens via explicit Python service interfaces and Pydantic v2 DTOs—never direct cross-module table manipulation.
- **Future extraction path:** If ingestion OCR or courtroom simulation workers later demand independent scaling, the stateless Celery worker queues (`ingestion`, `extraction`, `simulation`, `eval`) can already scale horizontally on separate containers without rewriting business logic.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    User["Users: Student / Faculty / Researcher / Admin"]

    subgraph WebLayer["Frontend Layer (Next.js App Router)"]
        UI["React + TypeScript + Tailwind UI"]
        SSEClient["SSE Streaming Client"]
    end

    subgraph APILayer["Backend Modular Monolith (FastAPI + Pydantic v2)"]
        Router["API Gateway /api/v1 + Auth Middleware"]
        ModAuth["auth & rbac"]
        ModCases["cases & evidence"]
        ModDocs["documents"]
        ModCorpus["legal_corpus"]
        ModRAG["retrieval & rag"]
        ModExtract["extraction"]
        ModSim["simulations (LangGraph)"]
        ModEval["evaluation & audit"]
        LLMGateway["LLMProvider Abstraction"]
    end

    subgraph WorkerLayer["Async Background Processing (Celery)"]
        WIngest["Worker: ingestion (PyMuPDF + OCR + Embed)"]
        WExtract["Worker: extraction (Structured Outputs)"]
        WEval["Worker: evaluation (Batch Benchmarks)"]
    end

    subgraph DataLayer["Data & Storage Layer"]
        PG[("PostgreSQL 16 + pgvector + FTS")]
        Redis[("Redis 7 (Broker, Rate Limits, Cache)")]
        ObjStore[("Object Storage (Local FS / S3-compatible)")]
    end

    subgraph External["External Services"]
        LLM["LLM APIs (Gemini / OpenAI / Anthropic / Local)"]
        OpenData["AWS Open Data (CC-BY-4.0 SC/HC) & India Code"]
    end

    User --> UI
    UI --> Router
    SSEClient --> Router
    Router --> ModAuth & ModCases & ModDocs & ModCorpus & ModRAG & ModExtract & ModSim & ModEval
    ModRAG & ModExtract & ModSim --> LLMGateway
    LLMGateway --> LLM
    ModDocs --> ObjStore
    ModDocs & ModExtract & ModEval --> Redis
    Redis --> WIngest & WExtract & WEval
    WIngest --> ObjStore
    WIngest & WExtract & WEval --> PG
    WExtract & WEval --> LLMGateway
    ModAuth & ModCases & ModDocs & ModCorpus & ModRAG & ModExtract & ModSim & ModEval --> PG
    ModCorpus -.->|"Batch CLI ingestion"| OpenData
```

---

## 3. Technology Stack Evaluation & Trade-offs

Every proposed technology is evaluated below for **purpose, necessity, and trade-offs** rather than blindly accepted.

### 3.1 Frontend
| Technology | Purpose | Necessity | Trade-offs / Alternatives |
| :--- | :--- | :--- | :--- |
| **Next.js (App Router)** | Routing, layouts, SSR shell, build pipeline | High | Adds React Server Components mental model; justified for clean app structure, fast page loads, and industry demand. Keep business logic & secrets strictly in FastAPI backend. |
| **React + TypeScript** | Type-safe component UI & streaming state | Essential | Strict typing prevents API contract drift (pair with OpenAPI-generated TS types). |
| **Tailwind CSS** | Rapid, consistent design system | High | Slightly verbose JSX classes; eliminates separate CSS cascade bugs and speeds UI delivery. |

### 3.2 Backend
| Technology | Purpose | Necessity | Trade-offs / Alternatives |
| :--- | :--- | :--- | :--- |
| **Python 3.12+** | Unified runtime for backend, AI, OCR, and eval | Essential | Lower raw concurrency than Go/Rust, mitigated by `async` I/O and offloading CPU/long work to Celery. |
| **FastAPI** | Typed REST + SSE streaming API, auto OpenAPI | Essential | Clean dependency injection for auth/DB/services; integrates natively with Pydantic v2. |
| **Pydantic v2** | Request/response, config, and LLM output schemas | Essential | Rust-backed validation gives strict runtime contracts across API boundaries and structured LLM outputs. |
| **SQLAlchemy 2.0 + Alembic** | ORM/Core SQL + versioned schema migrations | Essential | Explicit migrations protect data integrity; avoid opaque auto-sync. |

### 3.3 AI Subsystem
| Technology | Purpose | Necessity | Trade-offs / Alternatives |
| :--- | :--- | :--- | :--- |
| **LangGraph** | Stateful, cyclic, checkpointed multi-agent courtroom graph | High | Steeper learning curve than plain loops, but natively solves checkpointing, Postgres persistence, conditional routing, and replayability required for courtroom simulations. |
| **Provider-Independent `LLMProvider`** | Abstract vendor SDKs behind a thin internal protocol | Essential | Slight upfront design cost (~100–200 LoC); avoids vendor lock-in and enables model benchmarking & fallback. Do **not** wrap with heavy speculative frameworks. |
| **Sentence Transformers** | Local dense embeddings & cross-encoder reranking | High | Zero per-token embedding cost & full data privacy; requires CPU/RAM (~1–2 GB model footprint) during ingestion/inference. |
| **Hybrid Search + Reranking** | Combines semantic (`pgvector`) + exact lexical (`tsvector`) | Essential | Critical in law: exact section numbers (`Sec. 302 IPC`, `Sec. 103 BNS`) fail under pure vector search. |
| **Custom Eval Harness** | Golden-dataset metrics & regression reporting | Essential | Lightweight Python runner tied directly to DB schemas; avoids SaaS lock-in while allowing optional integration with tracing tools later. |

### 3.4 Data & Async Infrastructure
| Technology | Purpose | Necessity | Trade-offs / Alternatives |
| :--- | :--- | :--- | :--- |
| **PostgreSQL 16 + `pgvector`** | Single source of truth for relational, FTS, and vector data | Essential | **Major trade-off win:** Avoids operating a separate vector DB (Qdrant/Pinecone/Milvus), eliminating dual-write sync bugs and simplifying transactional ACL filtering. |
| **Redis 7** | Celery broker, rate limiting, short-TTL query cache | Essential | Lightweight single container; **never** used as primary durable storage for cases or simulation transcripts. |
| **Celery** | Async durable execution for OCR, chunking, extraction, eval | High | Battle-tested Python task queue with retries/backoff; requires explicit idempotency design. Simpler than Temporal for MVP scope. |
| **Object Storage (Local FS → S3-compatible)** | Store raw PDFs/DOCX separately from DB blobs | Essential | Abstract behind a tiny `BlobStorage` interface (`put`, `get`, `delete`, `exists`) so local dev needs zero MinIO overhead while production plugs into S3/R2 cleanly. |

### 3.5 Document Processing & Engineering Tooling
| Technology | Purpose | Necessity | Trade-offs / Alternatives |
| :--- | :--- | :--- | :--- |
| **PyMuPDF (`fitz`)** | Fast text, page, and layout/span extraction from PDFs | Essential | Very fast and accurate on digital PDFs; license note: AGPL/commercial licensing must be reviewed if NYVANTA is ever distributed commercially (acceptable for internal/educational portfolio; document `pypdf`/`pdfplumber` fallback option). |
| **Tesseract OCR** | Fallback OCR for scanned/image-only PDF pages | High | Free & reproducible locally; slower and lower accuracy on noisy scans than cloud Vision OCR—handled by recording per-page OCR confidence scores. |
| **Pytest, Ruff, MyPy** | Automated testing, linting/formatting, static typing | Essential | Zero runtime overhead; enforces production-grade hygiene in CI. |
| **Docker, Compose, GitHub Actions** | Reproducible dev/prod builds and CI verification | Essential | Minor local disk/RAM cost; guarantees identical environments across contributors. |

---

## 4. Component Boundaries & Communication Flows

### 4.1 Frontend ↔ Backend Boundary
- Frontend communicates **exclusively** with FastAPI over HTTP/HTTPS (`/api/v1/*`) and Server-Sent Events (SSE) for streaming RAG answers and courtroom simulation turns.
- Frontend **never** accesses PostgreSQL, Redis, LLM provider keys, or raw object storage directly.
- TypeScript API client types are generated from FastAPI's OpenAPI specification to prevent schema drift.

### 4.2 Asynchronous Document Ingestion Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant S as BlobStorage
    participant DB as PostgreSQL
    participant R as Redis
    participant W as Celery Worker

    U->>API: POST /api/v1/cases/{id}/documents (PDF)
    API->>API: Validate MIME, magic bytes, size, auth
    API->>S: Store raw file (sha256 key)
    API->>DB: Insert Document + DocumentVersion (status=queued)
    API->>R: Enqueue ingest_document_version(version_id)
    API-->>U: 202 Accepted (document_id, version_id, status=queued)

    R->>W: Deliver task
    W->>DB: Set status=processing (idempotent lock)
    W->>S: Read raw PDF
    W->>W: PyMuPDF extract (+ Tesseract OCR if sparse text)
    W->>W: Structure-aware chunking + embeddings
    W->>DB: Upsert RetrievalChunks + update status=indexed
    W->>DB: Write AuditEvent (document_indexed)
```

### 4.3 Streaming RAG & Citation Verification Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant Ret as Hybrid Retriever
    participant DB as PostgreSQL (pgvector + FTS)
    participant LLM as LLMProvider
    participant Ver as Citation Verifier

    U->>API: POST /api/v1/rag/query (stream=true)
    API->>API: Auth, RBAC, rate-limit check
    API->>Ret: Retrieve top-K (mandatory tenant + regime SQL filter)
    Ret->>DB: Dense + Lexical search -> RRF -> Rerank
    DB-->>Ret: Authorized Chunks + Provenance
    alt Insufficient Evidence
        API-->>U: SSE event: abstention notice
    else Sufficient Evidence
        API->>LLM: Stream grounded prompt (chunks with [C1..Cn] IDs)
        LLM-->>API: Token stream
        API-->>U: SSE event: token chunks
        API->>Ver: Verify emitted citations & claim grounding
        Ver-->>API: Verification report (valid / flagged / regime_warning)
        API->>DB: Persist Message + AgentExecution trace
        API-->>U: SSE event: citations + verification + done
    end
```

### 4.4 Stateful Courtroom Simulation Flow (LangGraph)
- Each simulation run binds to a `thread_id = simulation_id` persisted via **LangGraph Postgres Checkpointer**.
- Graph execution is bounded by `max_turns` and `max_token_budget` to eliminate runaway cost loops.
- Every node transition (`judge_interject`, `opposing_counsel_rebut`, `grounding_check`, `evaluator_score`) commits state to PostgreSQL and writes an `AgentExecution` row containing model ID, prompt version, token counts, latency, and estimated cost.
- If an LLM provider times out mid-turn, the run transitions to `paused_recoverable` and can resume cleanly from the last committed node checkpoint.

---

## 5. Deployment Architecture (Target Topology)

- **Local Development (Docker Compose):**
  - `frontend` (Next.js dev server)
  - `api` (FastAPI / Uvicorn)
  - `worker` (Celery consuming `ingestion`, `extraction`, `eval` queues)
  - `postgres` (PostgreSQL 16 + `pgvector` extension)
  - `redis` (Redis 7)
  - Local named volume for uploaded documents (`BlobStorage` local adapter)
- **Production-Style Reference Deployment (Future / Optional Cloud):**
  - Reverse proxy (Caddy / Nginx / Cloud ALB) terminating TLS
  - Stateless `api` and horizontally scaled `worker` containers
  - Managed PostgreSQL (`pgvector` enabled) with automated daily backups & PITR
  - Managed Redis
  - S3-compatible object storage with private buckets and encryption at rest
  - Centralized structured JSON log aggregation + Prometheus/OpenTelemetry-compatible metrics endpoint

---

## 6. Architectural Invariants

1. **Single Source of Truth:** PostgreSQL holds all durable relational, full-text, vector, checkpoint, trace, and audit state.
2. **Idempotent Jobs:** Every Celery task keys side effects by `(resource_id, version, stage)` so retries never duplicate chunks or corrupt state.
3. **Mandatory Retrieval ACL:** No retrieval query may execute without an explicit `tenant_scope` predicate.
4. **Traceability:** No LLM response may be returned to a user without recording an `AgentExecution` record (model, prompt version, token counts, latency, cost estimate, status).
5. **Version Pinning:** Every `Simulation` pins `model_config_version` and `prompt_bundle_version` at creation for reproducibility.
