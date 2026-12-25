# NYVANTA — MVP Scope & Scope Control

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Related Docs** | [NYVANTA_PRD.md](./NYVANTA_PRD.md), [PRODUCT_ROADMAP.md](./PRODUCT_ROADMAP.md) |

---

## 1. Scope Governance Rule

NYVANTA is a flagship engineering portfolio project with a wide conceptual domain. To prevent premature complexity and unfinished features, scope is strictly divided into four buckets:

1. **MVP (Must-Have)** — Core vertical slice proving production-style engineering across ingestion, hybrid RAG, citation verification, stateful courtroom simulation, evaluation, and observability.
2. **Post-MVP (Should-Have)** — High-value academic/collaboration enhancements built only after MVP passes CI and evaluation gates.
3. **Future Enhancements (Could-Have)** — Advanced capabilities requiring significant extra infrastructure or specialized data/voice pipelines.
4. **Explicitly Excluded** — Out-of-scope permanently due to legal, ethical, licensing, or focus constraints.

---

## 2. MVP Features (Phases 1–10)

| Domain | Included in MVP |
| :--- | :--- |
| **Auth & Security** | Email/password signup & login (Argon2id + JWT access/refresh), RBAC (`student`, `faculty`, `researcher`, `admin`), tenant isolation, rate limiting, audit events. |
| **Case & Document Management** | CRUD for Cases with legal regime metadata (`PRE_2024_CODES` / `POST_2024_CODES`), PDF/DOCX/TXT upload, magic-byte & size validation, SHA-256 deduplication, immutable `DocumentVersion` records. |
| **Async Ingestion Pipeline** | Celery + Redis worker pipeline: PyMuPDF text extraction, Tesseract OCR fallback (for scanned PDFs), structural chunking, Sentence Transformers embeddings, `pgvector` + PostgreSQL FTS indexing, idempotent retries. |
| **Legal Corpus Baseline** | Curated, provenance-tracked subset of authoritative public Indian materials (CC-BY-4.0 Supreme Court judgments sample + selected central statutes covering `IPC`/`CrPC`/`IEA` & `BNS`/`BNSS`/`BSA` mapping metadata). |
| **Structured Extraction** | Pydantic-v2 validated extraction of parties, dates, facts, legal issues, cited statutes, cited precedents, and evidence items with span links to source chunks. |
| **Hybrid Search & Grounded RAG** | Dense (`pgvector`) + lexical (`tsvector`) hybrid retrieval merged via Reciprocal Rank Fusion (RRF), cross-encoder reranking, streaming SSE Q&A, inline citations, citation ID verification, explicit abstention on low evidence. |
| **AI Courtroom Simulation** | Stateful LangGraph workflow (Judge, Opposing Counsel, Grounding Checker, Evaluator) supporting opening → questioning → rebuttal → closing turns, Postgres-backed checkpointing, SSE streaming, reproducible model/prompt version pinning, automated rubric scorecard. |
| **Execution Traces & History** | Persistent simulation transcripts, retrieved authority logs, `AgentExecution` records (model, prompt version, tokens, latency, estimated cost), simulation history UI. |
| **AI Evaluation Framework** | Versioned human-reviewed golden dataset (starter benchmark), automated CLI runner computing Precision@K, Recall@K, citation correctness, answer correctness, unsupported claims, extraction F1, latency, and cost per task. |
| **DevOps & Quality** | Docker + Docker Compose reproducible local stack, Alembic migrations, `pytest`, `ruff`, `mypy`, GitHub Actions CI, structured JSON logging, health/readiness endpoints. |

---

## 3. Post-MVP Features (Phases 11–12)

- **Faculty Cohort & Template Sharing:** Faculty publishing read-only template cases to student groups; reviewing and annotating student simulation transcripts.
- **Human-in-the-Loop Verification UI:** Inline editing/approval of AI-extracted facts (`ai_generated` → `human_verified`) with diff tracking.
- **Admin Governance Console:** Rich UI for ingestion job controls, corpus freshness monitoring, prompt/model version registry, and cost dashboards.
- **Expanded Legal Corpus:** High Court judgments subset (AWS Open Data CC-BY-4.0) with court/bench filters and broader statute coverage beyond criminal codes (e.g., Contract Act, Constitution of India, CPC).
- **Document Side-by-Side Viewer:** Synchronized PDF viewer highlighting exact cited bounding boxes/pages when clicking RAG citations.
- **Automated Regression Gates in CI:** Blocking PRs that drop evaluation metrics below baseline thresholds on the golden dataset.

---

## 4. Future Enhancements (Beyond Phase 12)

- **Voice Courtroom Mode:** Real-time ASR (speech-to-text) and TTS (text-to-speech) with pacing/filler-word coaching.
- **Multi-Judge Appellate Bench:** Configurable panel of judges with distinct doctrinal focus areas (constitutional, evidentiary, procedural).
- **University SSO (OIDC / SAML):** Campus identity integration and institutional workspace provisioning.
- **Citation Network Graph:** Interactive visualization of how Supreme Court judgments follow, distinguish, or overrule earlier precedents (derived from verifiable corpus references).
- **Multilingual Regional Support:** Handling regional-language High Court/Supreme Court judgments via dedicated multilingual OCR and embeddings.

---

## 5. Explicitly Excluded (Never Build Under Current Charter)

- Autonomous legal advice or positioning as a substitute for qualified advocates.
- Scraping paywalled, proprietary, or ToS-restricted legal databases (e.g., SCC Online, Manupatra).
- Automated court filing or eCourts submission automation.
- Outcome prediction / "win probability" scoring or judge-bias profiling.
- Premature microservices decomposition (no Kubernetes, Kafka, separate vector DB cluster, or service mesh in Phases 0–12).
- Custom LLM pre-training or fine-tuning from scratch before RAG + prompt + reranking baselines are exhausted.
