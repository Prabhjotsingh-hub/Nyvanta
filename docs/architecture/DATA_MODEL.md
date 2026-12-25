# NYVANTA — Data Model & ER Specification

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Database Engine** | PostgreSQL 16 + `pgvector` + built-in Full-Text Search (`tsvector`) |
| **Migration Tool** | Alembic (SQLAlchemy 2.0 declarative models) |
| **Related Docs** | [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md), [API_SPECIFICATION.md](./API_SPECIFICATION.md), [LEGAL_DATA_STRATEGY.md](../product/LEGAL_DATA_STRATEGY.md) |

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned_to
    USERS ||--o{ CASES : owns
    USERS ||--o{ AUDIT_EVENTS : triggers

    CASES ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS ||--o{ RETRIEVAL_CHUNKS : splits_into
    DOCUMENT_VERSIONS ||--o{ EXTRACTED_FACTS : supports
    CASES ||--o{ EXTRACTED_FACTS : organizes
    CASES ||--o{ EVIDENCE : catalogs
    DOCUMENT_VERSIONS ||--o{ EVIDENCE : backs

    LEGAL_SOURCES ||--o{ RETRIEVAL_CHUNKS : splits_into

    CASES ||--o{ SIMULATIONS : hosts
    USERS ||--o{ SIMULATIONS : runs
    SIMULATIONS ||--o{ MESSAGES : records
    SIMULATIONS ||--o{ AGENT_EXECUTIONS : traces
    SIMULATIONS ||--o{ EVALUATION_RESULTS : scored_by
    AGENT_EXECUTIONS ||--o{ EVALUATION_RESULTS : evaluated_by
    MESSAGES ||--o{ AGENT_EXECUTIONS : produced_by
```

---

## 2. Core Entities & Schema Design

All primary keys use **UUIDv4/v7** (`uuid` type). All timestamps use `timestamptz` stored in **UTC**. Soft-deletable user resources include `deleted_at` (nullable).

### 2.1 Identity & Access
| Entity | Key Columns | Constraints / Notes |
| :--- | :--- | :--- |
| **`users`** | `id`, `email` (unique, lowercased), `password_hash` (Argon2id), `full_name`, `is_active`, `tenant_id` (UUID), `created_at`, `updated_at` | `tenant_id` defaults to user's own UUID in MVP (single-user workspace) and scales cleanly to university/cohort workspaces later. |
| **`roles`** | `id`, `name` (unique enum: `student`, `faculty`, `researcher`, `admin`), `description` | Seeded via migration/seed script. |
| **`user_roles`** | `user_id` (FK), `role_id` (FK), `assigned_by` (FK nullable), `assigned_at` | Composite PK `(user_id, role_id)`. |
| **`refresh_tokens`** | `id`, `user_id` (FK), `family_id` (UUID), `token_hash` (unique), `expires_at`, `revoked_at` (nullable), `replaced_by_id` (FK nullable), `created_at` | Stores hashed refresh tokens for rotation & reuse detection (revoking entire `family_id` on token reuse). |

> **Cohort Sharing Note (Phase 11):** In MVP, `users.tenant_id` defaults to each user's own UUID for strict single-user isolation. Cross-user `cohort` visibility on `cases` is **deferred to Phase 11**, which will introduce explicit `cohorts` and `cohort_members` grant tables rather than loosening `tenant_id` isolation.

### 2.2 Cases, Documents & Versioning
| Entity | Key Columns | Constraints / Notes |
| :--- | :--- | :--- |
| **`cases`** | `id`, `tenant_id`, `owner_id` (FK `users`), `title`, `description`, `jurisdiction` (`india_supreme`, `india_high_court`, `india_trial`, `moot`), `incident_date` (nullable), `legal_regime` (enum), `status` (`draft`, `active`, `archived`), `visibility` (`private`, `cohort`), `created_at`, `updated_at`, `deleted_at` | `legal_regime` ∈ `{PRE_2024_CODES, POST_2024_CODES, CONTINUING_GENERAL, DUAL_APPLICABILITY}`. |
| **`documents`** | `id`, `case_id` (FK), `tenant_id`, `title`, `doc_type` (`moot_proposition`, `fir`, `charge_sheet`, `pleading`, `judgment_upload`, `statute_upload`, `other`), `current_version_id` (FK nullable), `created_at`, `deleted_at` | Logical container across immutable uploads. |
| **`document_versions`** | `id`, `document_id` (FK), `tenant_id`, `version_number` (int), `storage_key`, `original_filename`, `mime_type`, `file_size_bytes`, `sha256_hash`, `page_count`, `ocr_used` (bool), `ocr_avg_confidence` (float nullable), `ingestion_status` (`queued`, `processing`, `indexed`, `failed`), `error_message` (nullable), `created_at` | Unique `(document_id, version_number)`. Immutable once written. |

### 2.3 Extracted Knowledge & Evidence
| Entity | Key Columns | Constraints / Notes |
| :--- | :--- | :--- |
| **`extracted_facts`** | `id`, `case_id` (FK), `document_version_id` (FK), `tenant_id`, `fact_type` (`fact`, `issue`, `party`, `date_event`, `cited_statute`, `cited_precedent`, `holding`), `content` (text), `structured_payload` (JSONB), `source_chunk_id` (FK nullable), `page_start` (int), `page_end` (int), `confidence` (float), `review_status` (`ai_generated`, `human_verified`, `rejected`), `verified_by` (FK nullable), `created_at`, `updated_at` | Preserves traceability from extracted item back to exact page/chunk. |
| **`evidence`** | `id`, `case_id` (FK), `document_version_id` (FK nullable), `tenant_id`, `label`, `evidence_type` (`documentary`, `oral`, `electronic_digital`, `material`), `description`, `legal_regime` (enum), `admissibility_note` (text nullable), `page_ref` (text nullable), `created_at`, `updated_at` | Tracks electronic-evidence distinctions under `IEA_1872` vs `BSA_2023`. |

### 2.4 Public Legal Corpus & Retrieval Chunks
| Entity | Key Columns | Constraints / Notes |
| :--- | :--- | :--- |
| **`legal_sources`** | `id`, `source_type` (`judgment`, `statute`, `amendment`, `rule`), `title`, `citation` (nullable), `court` (nullable), `decision_date` (nullable), `act_code` (nullable, e.g. `IPC_1860`, `BNS_2023`), `section_ref` (nullable), `legal_regime` (enum), `effective_from` (date nullable), `repealed_on` (date nullable), `provision_status` (`in_force`, `deferred_commencement`, `repealed`, `amended`), `savings_clause_ref` (text nullable), `source_name`, `source_url`, `license`, `attribution_text`, `retrieved_at`, `content_sha256`, `version_tag`, `ingestion_status` (`pending`, `indexed`, `superseded`, `revoked`), `is_active` (bool), `created_at` | Canonical provenance table. Supports provision-level commencement tracking and soft-revocation (`is_active = false`, `ingestion_status = 'revoked'`). |
| **`retrieval_chunks`** | `id`, `owner_scope` (`public`, `tenant`), `tenant_id` (nullable if `public`), `legal_source_id` (FK nullable), `document_version_id` (FK nullable), `chunk_index` (int), `content` (text), `token_count` (int), `page_start` (int nullable), `page_end` (int nullable), `section_heading` (text nullable), `legal_regime` (enum), `court` (nullable), `effective_date` (date nullable), `ocr_confidence` (float nullable), `embedding` (`vector(384)` or configured dim), `search_vector` (`tsvector` generated), `metadata_json` (JSONB), `is_active` (bool), `created_at` | **CHECK constraints:** `(owner_scope = 'public' AND tenant_id IS NULL AND legal_source_id IS NOT NULL AND document_version_id IS NULL) OR (owner_scope = 'tenant' AND tenant_id IS NOT NULL AND document_version_id IS NOT NULL AND legal_source_id IS NULL)`. |

> **Embedding Dimension Policy:** The exact `vector(N)` dimension is pinned to the chosen embedding model (e.g., `384` for `bge-small-en-v1.5` / `all-MiniLM-L6-v2` or `768`/`1024` for larger models) via configuration and Alembic migration. Switching embedding models requires a versioned re-indexing job.

### 2.5 Courtroom Simulations, Traces & Evaluation
| Entity | Key Columns | Constraints / Notes |
| :--- | :--- | :--- |
| **`simulations`** | `id`, `case_id` (FK), `tenant_id`, `user_id` (FK), `title`, `user_role` (`petitioner_counsel`, `respondent_counsel`, `observer`), `bench_mode` (`appellate_strict`, `trial_procedural`, `moot_coaching`), `legal_regime` (enum), `status` (`created`, `in_progress`, `paused_recoverable`, `completed`, `failed`, `cancelled`), `current_stage` (`opening`, `questioning`, `rebuttal`, `closing`, `evaluated`), `turn_count` (int), `max_turns` (int), `model_config_version` (text), `prompt_bundle_version` (text), `checkpoint_thread_id` (text unique), `started_at`, `completed_at` | Pinned config + LangGraph Postgres checkpointer (`checkpoints` tables managed by LangGraph). |
| **`messages`** | `id`, `simulation_id` (FK nullable), `case_id` (FK nullable), `tenant_id`, `sender_type` (`user`, `judge_agent`, `opposing_counsel_agent`, `grounding_agent`, `rag_assistant`, `system`), `turn_number` (int nullable), `content` (text), `cited_chunk_ids` (UUID[]), `verification_summary` (JSONB nullable), `created_at` | Stores both standalone RAG Q&A turns and courtroom simulation turns. |
| **`agent_executions`** | `id`, `tenant_id`, `simulation_id` (FK nullable), `message_id` (FK nullable), `agent_name` (text), `graph_node` (text nullable), `provider` (text), `model_id` (text), `prompt_version` (text), `input_tokens` (int), `output_tokens` (int), `latency_ms` (int), `estimated_cost_usd` (numeric(10,6)), `retrieved_chunk_ids` (UUID[]), `status` (`success`, `retry`, `timeout`, `error`, `abstained`), `error_code` (text nullable), `trace_payload` (JSONB), `created_at` | Full observability trace for every LLM/agent step. Never stores raw secrets or API keys. |
| **`evaluation_results`** | `id`, `run_id` (UUID), `dataset_version` (text), `target_type` (`rag_query`, `extraction`, `simulation`, `benchmark_suite`), `simulation_id` (FK nullable), `agent_execution_id` (FK nullable), `metric_name` (text), `metric_value` (float), `passed_threshold` (bool nullable), `rubric_details` (JSONB), `is_human_reviewed` (bool), `reviewer_id` (FK nullable), `created_at` | Supports both automated simulation rubric scores and offline golden-dataset benchmark runs. |
| **`audit_events`** | `id`, `actor_user_id` (FK nullable), `tenant_id` (nullable), `action` (text, e.g. `auth.login`, `document.upload`, `access.denied`), `resource_type` (text), `resource_id` (text nullable), `ip_address` (inet nullable), `request_id` (text), `outcome` (`success`, `denied`, `error`), `details` (JSONB), `created_at` | **Append-only** table. Application DB role has `INSERT`/`SELECT` only (no `UPDATE`/`DELETE`). |

---

## 3. Critical Indexes

- `retrieval_chunks`:
  - **HNSW vector index** on `embedding` (`vector_cosine_ops`) for fast approximate nearest neighbor search.
  - **GIN index** on `search_vector` (`tsvector`) for fast lexical/BM25-style ranking.
  - Composite B-tree index on `(owner_scope, tenant_id, is_active, legal_regime)`.
  - B-tree index on `document_version_id` and `legal_source_id`.
- `document_versions`: Unique `(document_id, version_number)`; index on `(tenant_id, ingestion_status)`.
- `cases`: Index on `(tenant_id, owner_id, status)`.
- `agent_executions`: Index on `(simulation_id, created_at)` and `(provider, model_id, created_at)`.
- `audit_events`: Index on `(created_at DESC)`, `(actor_user_id, created_at)`, `(action, created_at)`.

---

## 4. Storage Sizing & Pruning Policy (Post-MVP Operations)

- **High-volume JSONB tables** (`agent_executions`, `audit_events`, and LangGraph `checkpoints`):
  - Keep `trace_payload` compact (store chunk UUIDs and truncated previews rather than duplicating full raw chunk text).
  - Archive/prune expired LangGraph intermediate checkpoints and `audit_events` older than the configured retention window (e.g., 12–24 months) via scheduled maintenance jobs in production.
