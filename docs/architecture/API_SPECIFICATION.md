# NYVANTA — API Specification (Design Contract)

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Base Path** | `/api/v1` |
| **Protocol** | HTTPS / JSON (with SSE `text/event-stream` for streaming AI endpoints) |
| **Status** | Design only — **no endpoints implemented in Phase 0** |

---

## 1. Global Conventions

- **Naming:** RESTful plural nouns, snake_case JSON fields, kebab-case sub-actions where unavoidable.
- **IDs & Dates:** UUID strings for IDs; ISO-8601 UTC timestamps (`2026-12-26T01:00:00Z`).
- **Pagination:** Offset/limit (`?limit=20&offset=0`, max `limit=100`) returning `{ "items": [...], "total": int, "limit": int, "offset": int }`. Cursor pagination may be adopted for `audit_events` and `messages`.
- **Correlation:** Every request accepts/generates `X-Request-ID`, echoed in response headers and error payloads.
- **Idempotency:** Async mutating endpoints (`POST .../documents`, `POST .../extract`, `POST .../simulations`) support optional `Idempotency-Key` header backed by a short-TTL Redis key (`idem:{tenant_id}:{route}:{key}`, e.g., 24h) returning the original response payload on replay.
- **Cohort Access Note:** Endpoints marked `Owner/Cohort` enforce strict **Owner-only** access in MVP; cohort sharing is enabled in Phase 11 alongside the `cohorts`/`cohort_members` tables.
- **Streaming (SSE):** Events use typed frames: `event: token`, `event: citation`, `event: verification`, `event: abstention`, `event: stage`, `event: error`, `event: done`.

### Standard Error Envelope
All `4xx`/`5xx` responses conform to a single Pydantic v2 schema:
```json
{
  "code": "VALIDATION_ERROR",
  "message": "Uploaded file exceeds maximum allowed size of 25 MB.",
  "details": { "max_bytes": 26214400, "received_bytes": 31000000 },
  "request_id": "req_01j...",
  "timestamp": "2026-12-26T01:00:00Z"
}
```

Standard error codes: `UNAUTHORIZED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404), `CONFLICT` (409), `UNSUPPORTED_MEDIA_TYPE` (415), `PAYLOAD_TOO_LARGE` (413), `VALIDATION_ERROR` (422), `RATE_LIMITED` (429), `LLM_PROVIDER_ERROR` (502), `SERVICE_UNAVAILABLE` (503).

### Authentication Requirements
- **Public:** `/health/live`, `/health/ready`, `/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/refresh`.
- **Authenticated (Bearer JWT access token):** All other `/api/v1/*` endpoints.
- **Role-Restricted:** Admin endpoints enforce `admin` role server-side; ownership checks enforce `tenant_id` match on all case/document/simulation resources.

---

## 2. Endpoint Groups

### 2.1 Health & Diagnostics (Unversioned)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `GET` | `/health/live` | Public | Process liveness probe (`200 OK`). |
| `GET` | `/health/ready` | Public | Readiness check for PostgreSQL, Redis, and storage adapter (`200` / `503`). |

### 2.2 Authentication & Current User (`/api/v1/auth`, `/api/v1/users`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public | Register account (assigns `student` by default). |
| `POST` | `/api/v1/auth/login` | Public | Verify credentials; return short-lived access token + HttpOnly refresh token cookie. |
| `POST` | `/api/v1/auth/refresh` | Refresh Token | Rotate refresh token and issue new access token. |
| `POST` | `/api/v1/auth/logout` | Auth | Revoke current refresh session. |
| `GET` | `/api/v1/users/me` | Auth | Return profile, roles, tenant ID, and quota summary. |

### 2.3 Cases (`/api/v1/cases`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/cases` | Auth | Create case with metadata & `legal_regime` (suggests regime from `incident_date` if provided). |
| `GET` | `/api/v1/cases` | Auth | List cases accessible to user (filter by `status`, `legal_regime`, search query). |
| `GET` | `/api/v1/cases/{case_id}` | Owner/Cohort | Retrieve case details + document/fact/simulation counts. |
| `PATCH` | `/api/v1/cases/{case_id}` | Owner | Update case metadata/status. |
| `DELETE` | `/api/v1/cases/{case_id}` | Owner | Soft-delete case and schedule derived chunk deactivation. |

### 2.4 Documents & Ingestion (`/api/v1/cases/{case_id}/documents`, `/api/v1/documents`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/cases/{case_id}/documents` | Owner | Multipart upload (PDF/DOCX/TXT); validate, store, create `DocumentVersion`, enqueue Celery job (`202 Accepted`). |
| `GET` | `/api/v1/cases/{case_id}/documents` | Owner/Cohort | List documents with latest version status. |
| `GET` | `/api/v1/documents/{document_id}` | Owner/Cohort | Retrieve document metadata and version history. |
| `POST` | `/api/v1/documents/{document_id}/versions` | Owner | Upload new immutable version of an existing document (`202 Accepted`). |
| `GET` | `/api/v1/document-versions/{version_id}/status` | Owner/Cohort | Poll ingestion status, page count, OCR metrics, and error info if failed. |
| `POST` | `/api/v1/document-versions/{version_id}/retry` | Owner | Idempotently retry a `failed` ingestion job (`202 Accepted`). |
| `DELETE` | `/api/v1/documents/{document_id}` | Owner | Soft-delete document and mark derived chunks inactive. |

### 2.5 Structured Extraction & Evidence (`/api/v1/cases/{case_id}`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/cases/{case_id}/extract` | Owner | Enqueue async Pydantic-validated fact/issue/provision extraction (`202 Accepted`). |
| `GET` | `/api/v1/cases/{case_id}/extract/status` | Owner/Cohort | Poll extraction job status (`queued`, `processing`, `completed`, `failed`) and item counts. |
| `GET` | `/api/v1/cases/{case_id}/facts` | Owner/Cohort | List extracted facts/timeline/issues filterable by `fact_type` and `review_status`. |
| `PATCH` | `/api/v1/facts/{fact_id}` | Owner/Faculty* | *(Post-MVP HITL)* Approve, reject, or edit fact content while preserving AI provenance. |
| `POST` | `/api/v1/cases/{case_id}/evidence` | Owner | Create evidence entry linked to document version & legal regime. |
| `GET` | `/api/v1/cases/{case_id}/evidence` | Owner/Cohort | List evidence items for case. |
| `PATCH` | `/api/v1/evidence/{evidence_id}` | Owner | Update evidence metadata or admissibility notes. |
| `DELETE` | `/api/v1/evidence/{evidence_id}` | Owner | Remove evidence item. |

### 2.6 Legal Corpus Search & Grounded RAG (`/api/v1/corpus`, `/api/v1/search`, `/api/v1/rag`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/corpus/sources/{source_id}` | Auth | Fetch public legal source metadata, license, attribution, URL, and regime dates. |
| `POST` | `/api/v1/search` | Auth | Hybrid search (`dense + lexical + RRF + rerank`) across public corpus + optionally scoped `case_id` uploads. Returns ranked chunks with scores and provenance. |
| `POST` | `/api/v1/rag/query` | Auth | Grounded legal Q&A (supports optional `case_id` scoping + `stream: true` SSE). Enforces mandatory citation IDs, verification report, and abstention when evidence is weak. |
| `GET` | `/api/v1/rag/chunks/{chunk_id}` | Auth (ACL) | Inspect full chunk text, page coordinates, and provenance (403/404 if unauthorized). |

### 2.7 Courtroom Simulations (`/api/v1/simulations`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/simulations` | Owner | Create simulation bound to `case_id`, `user_role`, `bench_mode`, `legal_regime`, pinned model/prompt versions. |
| `GET` | `/api/v1/simulations` | Auth | List user's simulations (or assigned cohort simulations for `faculty` post-MVP). |
| `GET` | `/api/v1/simulations/{simulation_id}` | Owner/Faculty* | Get simulation metadata, stage, turn count, status, and rubric scorecard if completed. |
| `POST` | `/api/v1/simulations/{simulation_id}/turns` | Owner | Submit user counsel argument; triggers LangGraph turn execution (Judge / Opposing Counsel / Grounding Check). Supports SSE streaming. |
| `POST` | `/api/v1/simulations/{simulation_id}/resume` | Owner | Resume a `paused_recoverable` simulation from its last Postgres checkpoint. |
| `POST` | `/api/v1/simulations/{simulation_id}/conclude` | Owner | End arguments and run Evaluator node to produce structured rubric scorecard. |
| `POST` | `/api/v1/simulations/{simulation_id}/cancel` | Owner | Cancel an in-progress run safely. |
| `GET` | `/api/v1/simulations/{simulation_id}/messages` | Owner/Faculty* | Paginated full transcript with inline citations & verification flags. |
| `GET` | `/api/v1/simulations/{simulation_id}/traces` | Owner/Faculty* | List `AgentExecution` records (model, prompt version, tokens, latency, cost, retrieved chunk IDs). |

### 2.8 Administration, Evaluation & Audit (`/api/v1/admin`)
| Method | Path | Auth | Responsibility |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/users` | `admin` | List users, roles, status, and usage summary. |
| `PATCH` | `/api/v1/admin/users/{user_id}/roles` | `admin` | Assign/revoke roles (writes `AuditEvent`). |
| `POST` | `/api/v1/admin/corpus/ingest` | `admin` | Enqueue authorized public legal corpus snapshot ingestion job (`202 Accepted`). |
| `GET` | `/api/v1/admin/evaluations` | `admin` | Read-only listing of offline benchmark evaluation runs and metric summaries (evaluations execute via CLI in MVP). |
| `GET` | `/api/v1/admin/audit-events` | `admin` | Query append-only audit log by actor, action, date range, outcome. |
| `GET` | `/api/v1/admin/metrics/ai` | `admin` | Aggregate token usage, estimated spend, latency p50/p95, and error rates. |
