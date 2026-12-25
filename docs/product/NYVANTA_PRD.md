# NYVANTA — Product Requirements Document (PRD)

| Field | Value |
| :--- | :--- |
| **Product Name** | NYVANTA — AI-Powered Legal Intelligence & Case Analysis Platform |
| **Document Version** | `0.1.0-phase0` |
| **Status** | Phase 0 Specification Baseline |
| **Last Updated** | 2026-12-26 |
| **Jurisdiction Focus** | India (Central Statutes & Constitutional/Appellate Jurisprudence) |
| **Audience** | Product, Architecture, Engineering, AI/ML, Legal Education Stakeholders |

> **Important Disclaimer:** NYVANTA is an **educational, research, and experimentation platform**. It does **not** provide legal advice, create an advocate-client relationship, or replace qualified legal professionals. Every AI-generated output must display source provenance, confidence/verification status, and an educational-use notice.

---

## 1. Product Vision

NYVANTA is an AI-powered legal intelligence and educational courtroom simulation platform focused initially on Indian legal materials. It combines **source-grounded Retrieval-Augmented Generation (RAG)**, **structured case-document analysis**, and **stateful multi-agent courtroom simulations** inside a rigorous, observable, and auditable engineering platform.

Beyond functional utility for law students, faculty, and legal researchers, NYVANTA is engineered as a flagship production-style system demonstrating advanced capabilities across:
1. Generative AI engineering (hybrid RAG, reranking, citation verification, stateful LangGraph orchestration, systematic evaluation).
2. Backend engineering (FastAPI modular monolith, async processing, idempotent Celery jobs, PostgreSQL + pgvector, strict Pydantic v2 contracts).
3. Full-stack development (Next.js App Router, React, TypeScript, Tailwind CSS, streaming UX, citation inspection).
4. System architecture (clear bounded contexts, checkpointed workflows, failure recovery, reproducibility).
5. AI evaluation and reliability (offline golden datasets, claim-level grounding checks, regression gates).
6. Software engineering and DevOps (Docker, Compose, CI pipelines, linting, typing, automated testing).

---

## 2. Problem Statement

Indian legal education and early-stage legal research face four recurring structural gaps:

1. **Fragmented Source Grounding & Hallucination Risk:** General-purpose LLMs frequently fabricate Indian case citations, misattribute paragraphs, or conflate repealed colonial-era codes (`IPC`, `CrPC`, `IEA`) with the new criminal codes effective **1 July 2024** (`BNS`, `BNSS`, `BSA`).
2. **Passive Case Analysis:** Law students and researchers often read lengthy PDFs (FIRs, charge sheets, moot propositions, judgments) manually without structured extraction of facts, timeline events, issues, exhibits, and applicable statutory provisions.
3. **Scarce Courtroom Practice:** Quality moot-court coaching, hostile bench questioning, and structured rubric-based feedback are severely bottlenecked by faculty and senior-mentor availability.
4. **Opaque AI Behavior:** Existing educational AI tools rarely expose execution traces, retrieval sources, prompt/model versions, or objective evaluation metrics—making them unsuitable for rigorous academic review or reproducible experimentation.

---

## 3. Product Objectives

| ID | Objective | Measurable Outcome |
| :--- | :--- | :--- |
| **OBJ-1** | Deliver verifiable, source-grounded Indian legal Q&A | Proposed target: Citation correctness ≥ 95%, unsupported claim rate ≤ 5% on human-reviewed eval set |
| **OBJ-2** | Automate structured extraction from uploaded case files | Proposed target: Key fact/metadata extraction F1 ≥ 0.85 on curated sample dossiers |
| **OBJ-3** | Support temporally accurate dual-regime statutory awareness | 100% of statutory queries carry explicit legal-regime metadata (`PRE_2024_CODES` vs `POST_2024_CODES`) |
| **OBJ-4** | Enable stateful, reproducible AI courtroom simulations | Checkpointed multi-agent runs with full message history, trace logs, and rubric evaluation |
| **OBJ-5** | Provide institutional oversight and academic integrity | Role-based access control (RBAC), tenant isolation, audit logging, and simulation trace inspection |
| **OBJ-6** | Establish an engineering-grade evaluation & CI discipline | Reproducible Docker stack, automated tests, linting, type checking, and AI regression suite |

---

## 4. Target Users & Summary Personas

Detailed personas, permissions, and workflows are specified in [USER_PERSONAS.md](./USER_PERSONAS.md).

- **Law Student (`student`):** Uploads moot propositions/case PDFs, searches Indian judgments and statutes, inspects citations, practices structured courtroom simulations, reviews rubric feedback.
- **Law Faculty (`faculty`):** Creates academic cases/exercises, reviews student simulations and AI execution traces, validates source citations, monitors class progress and evaluation scores.
- **Legal Researcher (`researcher`):** Runs deep hybrid searches across judgments and dual-regime statutes, extracts structured facts/timelines, inspects chunk-level provenance, exports structured research summaries.
- **Platform Administrator (`admin`):** Manages users/roles/workspaces, oversees corpus ingestion pipelines, configures model providers/quotas/rate limits, monitors system health, AI cost/latency metrics, and audit logs.

---

## 5. Functional Requirements

Priorities follow MoSCoW (`M` = Must for MVP, `S` = Should / Post-MVP, `C` = Could / Future).

### 5.1 Identity, Access & Workspaces (`FR-AUTH`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-AUTH-01 | User registration, login, token refresh, and logout with hashed passwords (Argon2id) and short-lived JWT access tokens. | M |
| FR-AUTH-02 | Role-based access control enforcing permissions for `student`, `faculty`, `researcher`, and `admin`. | M |
| FR-AUTH-03 | Strict workspace/tenant isolation so private uploaded documents, cases, and simulations are inaccessible to unauthorized users. | M |
| FR-AUTH-04 | Optional SSO / OIDC integration for universities and law schools. | C |

### 5.2 Case Management & Document Ingestion (`FR-DOC`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-DOC-01 | Create, edit, list, archive, and delete legal cases with metadata (title, jurisdiction, incident/filing date, legal regime tag, status). | M |
| FR-DOC-02 | Upload PDF, DOCX, and plain-text legal documents with strict MIME/magic-byte validation, default limits (**25 MB** / **250 pages**), and SHA-256 deduplication. | M |
| FR-DOC-03 | Asynchronous ingestion pipeline (Celery) performing PyMuPDF text extraction, OCR fallback (Tesseract) for scanned pages, page/paragraph segmentation, chunking, embedding, and indexing. | M |
| FR-DOC-04 | Document versioning: re-uploading creates an immutable new `DocumentVersion` while preserving historical chunks and extraction provenance. | M |
| FR-DOC-05 | Real-time/polling ingestion status tracking (`queued` → `processing` → `indexed` / `failed`) with idempotent retries. | M |

### 5.3 Structured Extraction & Evidence Management (`FR-EXT`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-EXT-01 | Extract structured case elements (parties, dates, chronological facts, legal issues, cited statutes, cited precedents, procedural posture) into Pydantic-validated JSON linked to source document spans. | M |
| FR-EXT-02 | Allow users to manage Evidence items (documentary, oral, electronic/digital) with admissibility notes, BSA/IEA regime tags, and source links. | M |
| FR-EXT-03 | Allow human review/editing/approval of AI-extracted facts, preserving `ai_generated` vs `human_verified` status. | S |

### 5.4 Legal Corpus Search & Source-Grounded RAG (`FR-RAG`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-RAG-01 | Hybrid search combining dense vector similarity (`pgvector` HNSW/IVFFlat) and lexical search (PostgreSQL full-text `tsvector` BM25-style ranking) merged via Reciprocal Rank Fusion (RRF). | M |
| FR-RAG-02 | Optional cross-encoder reranking step over top-N candidate chunks before prompt assembly. | M |
| FR-RAG-03 | Metadata filtering by court, date range, source type (judgment/statute/case upload), and legal regime (`PRE_2024_CODES` / `POST_2024_CODES`). | M |
| FR-RAG-04 | Source-grounded Q&A returning streaming answers with inline citation markers linked to exact chunk IDs, page numbers, and verbatim quotes. | M |
| FR-RAG-05 | Post-generation citation verification flagging ungrounded claims, non-existent citation IDs, or regime mismatches. | M |
| FR-RAG-06 | Explicit abstention response when retrieved evidence is insufficient to support an answer. | M |

### 5.5 AI Courtroom Simulation (`FR-SIM`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-SIM-01 | Create simulation runs bound to a specific Case, user role (e.g., Petitioner Counsel / Respondent Counsel), court level (Moot Appellate / Trial Bench), legal regime, and pinned prompt/model versions. | M |
| FR-SIM-02 | Stateful multi-agent LangGraph workflow featuring specialized agents: **Judge (Bench)**, **Opposing Counsel**, **Legal Researcher/Grounding Checker**, and **Evaluator**. | M |
| FR-SIM-03 | Support structured turns (opening submissions, judicial questioning/interjections, rebuttal, closing summary) with streaming SSE output. | M |
| FR-SIM-04 | Persist checkpoints after every turn/node so interrupted or failed simulations can resume cleanly without data loss. | M |
| FR-SIM-05 | Post-session automated rubric evaluation scoring argument structure, statutory accuracy, citation grounding, responsiveness to bench questions, and evidentiary reasoning. | M |
| FR-SIM-06 | Simulation history browser displaying full turn transcript, retrieved authorities, agent execution trace, latency, and token cost. | M |
| FR-SIM-07 | Voice input/output (ASR/TTS) and speech-pacing analytics. | C |

### 5.6 Evaluation, Observability & Administration (`FR-OBS`)
| ID | Requirement | Priority |
| :--- | :--- | :--- |
| FR-OBS-01 | Record every LLM call and retrieval step as an `AgentExecution` record capturing model ID, prompt version, token counts, latency, estimated cost, and status. | M |
| FR-OBS-02 | Append-only `AuditEvent` log for authentication, uploads, access-control denials, simulation starts, and administrative changes. | M |
| FR-OBS-03 | Admin dashboard view for ingestion queue status, corpus statistics, rate-limit health, and evaluation benchmark summaries. | S |
| FR-OBS-04 | Offline evaluation CLI/runner executing golden-dataset checks (`Precision@K`, `Recall@K`, citation correctness, answer correctness, unsupported claim rate, extraction accuracy). | M |

---

## 6. Non-Functional Requirements

| Category | Requirement | Proposed Target |
| :--- | :--- | :--- |
| **Performance** | Hybrid search API p95 latency (excluding LLM generation) | ≤ 600 ms (at 100k chunks, warm index) |
| **Performance** | RAG Q&A Time-to-First-Token (TTFT) | ≤ 2.5 s (streaming SSE) |
| **Reliability** | Background ingestion job idempotency | 100% safe retry on identical `(document_version_id, stage)` |
| **Reliability** | Simulation checkpoint recovery | Resume from last committed LangGraph node checkpoint |
| **Scalability** | Concurrency baseline | Modular monolith handles 50 concurrent active users / 10 concurrent simulations in MVP deployment |
| **Security** | Encryption in transit & at rest | TLS 1.2+ in transit; Argon2id passwords; encrypted secrets/storage |
| **Privacy** | Retrieval Access Control | Zero cross-tenant chunk leakage verified by automated authorization tests |
| **Maintainability** | Code quality gates | `ruff`, `mypy --strict` (core modules), `pytest` CI pass required before merge |
| **Reproducibility** | Local developer setup | Single `docker compose up` bootstraps DB, Redis, API, worker, and frontend |
| **Compliance** | Legal data provenance | Every indexed public legal document stores `source_name`, `source_url`, `license`, and `retrieved_at` |

---

## 7. Key User Journeys

1. **Case Ingestion & Grounded Analysis (Student / Researcher):**
   User creates a Case → sets incident date (automatically suggesting `PRE_2024_CODES` or `POST_2024_CODES`) → uploads moot proposition PDF → monitors async ingestion → reviews extracted facts, timeline, and statutory references → asks RAG questions → clicks inline citations to inspect verbatim source excerpts.
2. **Guided Courtroom Simulation (Student):**
   User selects a Case → configures simulation (e.g., Petitioner Counsel, Appellate Bench, strict citation mode) → delivers opening argument → responds to Judge Agent interjections grounded in case facts and precedents → faces Opposing Counsel rebuttal → concludes session → reviews structured scorecard, citation accuracy flags, and full trace.
3. **Academic Review (Faculty):**
   Faculty reviews submitted student simulation transcripts → inspects `AgentExecution` grounding logs to distinguish student errors from AI retrieval limitations → compares rubric scores across cohort → attaches qualitative feedback.
4. **Corpus & Evaluation Operations (Admin):**
   Admin triggers ingestion of CC-BY-4.0 Supreme Court judgments batch or India Code statute snapshot → verifies metadata quality and regime tags → runs offline evaluation benchmark after prompt/model update → promotes config only if regression thresholds pass.

---

## 8. Success Metrics

> All quantitative thresholds below are **proposed Phase 0 engineering targets**, **not** validated results. Validation occurs during Phases 8–11 against human-reviewed evaluation datasets.

| Metric | Category | Proposed MVP Target | Measurement Method |
| :--- | :--- | :--- | :--- |
| Retrieval Precision@5 | AI / Retrieval | ≥ 0.75 | Human-labeled golden query set |
| Retrieval Recall@10 | AI / Retrieval | ≥ 0.85 | Human-labeled golden query set |
| Citation Correctness | AI / Grounding | ≥ 95% | Automated ID/span verification + human sample audit |
| Unsupported Factual Claim Rate | AI / Safety | ≤ 5% | Claim-level NLI / rubric judge audited by humans |
| Answer Correctness | AI / Quality | ≥ 4.0 / 5.0 | Rubric scoring on golden Q&A set |
| Document Extraction F1 | AI / Extraction | ≥ 0.85 | Field-level comparison against annotated sample dossiers |
| Simulation Task Completion | AI / Agents | ≥ 95% | Fraction of runs completing all turns without unhandled errors |
| Cross-Tenant Leak Rate | Security | 0% | Automated RBAC/isolation integration test suite |
| CI Pass Rate (Tests/Lint/Types) | Engineering | 100% on `main` | GitHub Actions required checks |

---

## 9. Explicit Exclusions

NYVANTA **explicitly excludes** the following from its scope and positioning:
- Practicing law, giving binding legal opinions, or acting as a substitute for a qualified advocate.
- Automated filing of pleadings/petitions with eCourts or any judicial portal.
- Real-time integration with live confidential client-matter systems of law firms.
- Unrestricted scraping of copyright-protected or paywalled legal databases (e.g., SCC Online, Manupatra).
- Predicting real-world judicial outcomes or judge-specific bias profiling.
- Guaranteeing legal completeness across all state/local laws and subordinate legislation during MVP.

---

## 10. Related Specification Documents

- [USER_PERSONAS.md](./USER_PERSONAS.md)
- [MVP_SCOPE.md](./MVP_SCOPE.md)
- [COMPETITOR_ANALYSIS.md](./COMPETITOR_ANALYSIS.md)
- [LEGAL_DATA_STRATEGY.md](./LEGAL_DATA_STRATEGY.md)
- [PRODUCT_ROADMAP.md](./PRODUCT_ROADMAP.md)
- [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md)
- [DATA_MODEL.md](../architecture/DATA_MODEL.md)
- [API_SPECIFICATION.md](../architecture/API_SPECIFICATION.md)
- [RISK_REGISTER.md](../architecture/RISK_REGISTER.md)
- [AI_STRATEGY.md](../ai/AI_STRATEGY.md)
- [SECURITY_AND_PRIVACY.md](../security/SECURITY_AND_PRIVACY.md)
