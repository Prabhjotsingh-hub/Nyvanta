# NYVANTA — AI Strategy, Architecture & Evaluation Specification

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Design Principle** | Grounded, measurable, cost-aware AI. Avoid unnecessary model complexity and speculative fine-tuning. |
| **Related Docs** | [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md), [LEGAL_DATA_STRATEGY.md](../product/LEGAL_DATA_STRATEGY.md), [DATA_MODEL.md](../architecture/DATA_MODEL.md) |

---

## 1. LLM Integration Architecture

NYVANTA uses a **thin, provider-independent `LLMProvider` protocol** inside `llm_gateway`:
- **Supported Provider Adapters (pluggable):** MVP implements **1 primary provider + 1 fallback/mock adapter** behind the protocol; additional adapters (Google Gemini, OpenAI, Anthropic, or OpenAI-compatible local/vLLM endpoints) can be added without modifying domain modules.
- **Core Interface Contract:**
  - `generate(messages, model_config, response_schema=None) -> LLMResponse`
  - `stream(messages, model_config) -> AsyncIterator[StreamDelta]`
- **Model Tiering (Cost & Latency Discipline):**
  - **Fast / Low-cost tier:** Query rewriting, citation-ID formatting checks, simple classification, routing decisions.
  - **Reasoning tier:** Grounded RAG synthesis, complex statutory analysis, Judge interjections, Opposing Counsel rebuttals, Rubric Evaluator scoring.
- **Prompt Versioning:** Every system prompt lives in version-controlled files under a `prompt_bundle_version` (e.g., `rag_v1.0`, `courtroom_v1.0`). No inline magic prompt strings scattered through route handlers.
- **Resilience:** Bounded retries with exponential backoff + jitter on transient `429`/`5xx`, explicit per-request timeouts, optional fallback provider config, and hard `max_output_tokens` caps.

---

## 2. Embedding & Document Ingestion Pipeline

### 2.1 Ingestion Stages (Celery Task Graph — Idempotent)
1. **Extract:** PyMuPDF (`fitz`) parses PDFs page-by-page preserving page numbers and block order. DOCX uses structured paragraph/table extraction.
2. **OCR Fallback:** If a PDF page yields sparse text (e.g., `< 50` alphanumeric characters) and contains images, route *that page only* through Tesseract OCR and record per-page `ocr_confidence`.
3. **Normalize:** Clean repeated headers/footers/page numbers, normalize Unicode whitespace, preserve Indian legal section markers (`Section 302`, `Art. 21`, `u/s 103 BNS`, case citations).
4. **Chunk:** Structure-aware hierarchical chunking (see Section 3).
5. **Embed:** Batch-encode chunks via local Sentence Transformers model (no external per-token embedding cost, zero private-document egress).
6. **Index:** Upsert into `retrieval_chunks` (`embedding` vector + auto-generated `search_vector` `tsvector`) inside PostgreSQL transactionally, keyed by `(document_version_id, chunk_index)`.

### 2.2 Embedding Strategy
- **Baseline MVP Choice:** Open-weights **Sentence Transformers** dense embedding model (e.g., `BAAI/bge-small-en-v1.5` at 384-dim or `BAAI/bge-base-en-v1.5` at 768-dim — finalized via Phase 4 benchmark against legal queries).
- **Why local over API embeddings:** Predictable latency, zero marginal cost when re-indexing corpus snapshots, full privacy for student/case uploads, and deterministic reproducibility.
- **Upgrade Path:** If multilingual regional judgments are added post-Phase 12, swap to a multilingual model via configuration + versioned re-indexing migration.

---

## 3. Chunking Strategy

Generic fixed-character splitting breaks Indian legal provisions and judicial reasoning mid-sentence. NYVANTA uses **structure-aware legal chunking**:

- **Statutes (`IPC`, `CrPC`, `IEA`, `BNS`, `BNSS`, `BSA`):** Split on **Section / Article / Rule boundaries** first. Keep short sections intact; sub-chunk very long sections at sub-section/clause boundaries while prepending Act name + section heading to every chunk.
- **Judgments & Case Uploads:** Split on **paragraph / heading boundaries** targeting **400–600 tokens** with **~60–80 token overlap** (10–15%). Prepend compact contextual header (`Title | Court/Date | Regime | Section Heading`) to prevent orphan pronoun references.
- **Metadata Attached per Chunk:** `page_start`, `page_end`, `section_heading`, `legal_regime`, `court`, `effective_date`, `ocr_confidence`, `owner_scope`, `tenant_id`.

---

## 4. Hybrid Retrieval & Reranking

```mermaid
flowchart LR
    Q["User Query + Filters (tenant, case, legal_regime, date)"]
    D["Dense Vector Search (pgvector HNSW, top 30)"]
    L["Lexical Search (PostgreSQL tsvector, top 30)"]
    RRF["Reciprocal Rank Fusion (RRF, top 25)"]
    RR["Cross-Encoder Reranker (top 5-8)"]
    G["Evidence Sufficiency Gate"]
    LLM["Grounded LLM Synthesis"]
    ABS["Explicit Abstention"]

    Q --> D & L
    D & L --> RRF --> RR --> G
    G -->|"Pass"| LLM
    G -->|"Below threshold"| ABS
```

- **Why Hybrid:** Indian legal queries mix semantic concepts (*"common intention in constructive liability"*) with exact statutory strings (*"Section 34 IPC"*, *"Section 3(5) BNS"*, *"Section 65B IEA"*). Neither pure dense nor pure BM25-style lexical search handles both reliably.
- **Reciprocal Rank Fusion (RRF):** Score(d) = `sum(1 / (k + rank_i(d)))` with `k = 60` (standard parameter-light baseline; tuned in Phase 8 evals).
- **Reranking:** Local cross-encoder (e.g., `BAAI/bge-reranker-base` or `cross-encoder/ms-marco-MiniLM-L-6-v2` selected by latency/quality trade-off) re-scores top 25 fused candidates down to top 5–8 chunks.
- **Mandatory ACL Injection:** Tenant and `legal_regime` predicates are applied inside SQL *before* RRF fusion so unauthorized chunks never enter candidate pools or prompts.

---

## 5. Citation Verification & Abstention

NYVANTA enforces a **two-layer grounding contract**:

1. **Generation Contract:** Retrieved chunks are injected into the prompt wrapped in explicit delimiters with short citation tags (`[C1]`, `[C2]`, …). The prompt instructs the model to cite *only* provided tags, distinguish `PRE_2024_CODES` from `POST_2024_CODES`, and abstain if evidence is insufficient.
2. **Post-Generation Verifier (Deterministic + Lightweight Check):**
   - **ID Validation:** Every emitted `[Cx]` tag must exist in the authorized retrieved set for that exact query; phantom tags are stripped and flagged (`invalid_citation_ref`).
   - **Quote/Span Alignment:** When verbatim quotes are emitted, check fuzzy/normalized substring match against chunk text.
   - **Regime Mismatch Check:** Flag if a case tagged `POST_2024_CODES` cites `IPC`/`CrPC`/`IEA` without framing it as historical/transitional context (and vice versa).
   - **Claim Grounding Flag (Eval + Strict Mode):** Optional lightweight NLI/judge pass flags substantive legal assertions lacking supporting chunks as `unsupported_claim`.
3. **Abstention Policy:** If top reranked score falls below a calibrated threshold (or zero relevant chunks survive metadata filtering), return an explicit **Insufficient Evidence / Abstention** response instead of guessing from parametric memory.

---

## 6. Multi-Agent Courtroom Simulation Architecture (LangGraph)

Rather than an uncontrolled swarm of autonomous chatbots, NYVANTA uses a **bounded, deterministic-skeleton LangGraph state machine**:

```mermaid
stateDiagram-v2
    [*] --> Initialize: Load Case, Facts, Regime & Pinned Versions
    Initialize --> CounselOpening: User submits opening argument
    CounselOpening --> GroundingCheck: Verify cited authorities & regime
    GroundingCheck --> JudgeInterject: Bench poses targeted question / probe
    JudgeInterject --> CounselResponse: User responds
    CounselResponse --> OpposingRebuttal: Opposing Counsel challenges weaknesses
    OpposingRebuttal --> GroundingCheck: Next turn (if turn_count < max_turns)
    OpposingRebuttal --> ClosingStage: User requests conclude or max_turns reached
    ClosingStage --> RubricEvaluator: Score arguments, citations, responsiveness
    RubricEvaluator --> [*]: Persist final scorecard & traces
```

### Agent Roles
1. **Judge Agent (`judge_agent`):** Simulates a realistic appellate/trial bench; asks focused doctrinal, factual, and procedural questions grounded in the Case dossier and retrieved corpus.
2. **Opposing Counsel Agent (`opposing_counsel_agent`):** Advances counter-arguments from the opposite side using verifiable chunks—never fabricating precedents.
3. **Grounding Checker (`grounding_agent`):** Deterministic citation verifier + lightweight LLM check ensuring both user submissions and AI agent turns flag unsupported claims or `IPC`/`BNS` regime errors.
4. **Evaluator Agent (`evaluator_agent`):** Produces a **Pydantic-validated rubric scorecard** at session end covering:
   - Issue framing & legal reasoning
   - Factual fidelity to case dossier
   - Statutory & regime accuracy
   - Citation grounding
   - Responsiveness to bench questions
   - Counter-argument handling

### Reliability & Reproducibility Controls
- **Postgres Checkpointer:** State persisted after every node transition (`thread_id = simulation_id`).
- **Hard Guardrails:** `max_turns` (default 8, configurable up to 20), `max_token_budget`, per-node timeout.
- **Reproducibility:** Simulation pins `model_config_version`, `prompt_bundle_version`, and retrieval `corpus_snapshot_tag`.

---

## 7. AI Evaluation Methodology & Proposed Targets

> **Critical Rule:** All figures in the "Proposed Target" column are **initial Phase 0 targets**, **not** validated benchmark results. Actual measured results will be recorded exclusively in Phase 8+ evaluation reports.

| Metric | Definition | Evaluation Method | Proposed Target |
| :--- | :--- | :--- | :---: |
| **Retrieval Precision@5** | Fraction of top-5 retrieved chunks judged relevant | Human-labeled golden query set | ≥ 0.75 |
| **Retrieval Recall@10** | Fraction of known relevant chunks appearing in top-10 | Human-labeled golden query set | ≥ 0.85 |
| **Citation Correctness** | % of emitted citations matching valid authorized chunks & supporting the linked claim | Automated ID/span check + human audit sample | ≥ 95% |
| **Answer Correctness** | Factual/doctrinal accuracy of answer against reference key | 1–5 rubric (human-reviewed + LLM judge calibrated on subset) | ≥ 4.0 / 5.0 |
| **Unsupported Factual Claim Rate** | % of atomic factual/legal claims unsupported by retrieved chunks | Claim-level verification on eval sample | ≤ 5% |
| **Document Extraction F1** | Precision/recall/F1 on parties, dates, issues, statutes | Field-level comparison vs annotated moot dossiers | ≥ 0.85 |
| **Agent Task Completion** | % of simulation runs completing without unhandled errors/loops | Automated simulation harness runs | ≥ 95% |
| **RAG Latency (TTFT)** | Time to first streamed token (p95, warm cache) | Automated benchmark load script | ≤ 2.5 s |
| **Cost per Task** | Estimated LLM USD cost per RAG query / full 8-turn simulation | Computed from logged `input_tokens`/`output_tokens` in `agent_executions` | RAG ≤ \$0.02 / Sim ≤ \$0.25 *(est. target)* |

### Building the Human-Reviewed Golden Evaluation Dataset
1. **Starter Size (Phase 8):** Curate **50–100 high-quality items** across:
   - Single-statute lookup (`IPC`, `CrPC`, `IEA`, `BNS`, `BNSS`, `BSA`)
   - Dual-regime / transitional applicability questions (pre- vs post-`2024-07-01`)
   - Supreme Court precedent synthesis from ingested CC-BY-4.0 judgments
   - Case-upload extraction dossiers (5–10 clearly marked fictional/academic moot PDFs)
   - **Negative / Abstention queries** (asking about absent documents or non-existent sections to test refusal behavior)
   - **Adversarial prompt-injection fixtures** (embedded instructions inside PDF text)
2. **Annotation Protocol:** Each item records `query`, `legal_regime`, `gold_chunk_ids`, `expected_key_points`, `should_abstain` (bool), `reviewed_by`, and `dataset_version`.
3. **LLM-as-Judge Calibration:** Whenever an LLM judge assists scoring, validate agreement against a human-scored subset (20–30%) before trusting automated trend lines.

---

## 8. Model Benchmarking & Cost/Latency Optimization

- **Benchmarking Workflow (Phase 8 & 12):** Run identical golden dataset versions across at least two model tiers (e.g., fast/cheap vs reasoning) and log side-by-side accuracy, citation correctness, p95 latency, and cost per task.
- **Cost & Latency Levers (Applied Progressively):**
  1. Keep embeddings & reranking local (zero API cost).
  2. Cache normalized search embeddings & identical public-corpus query results in Redis with short TTL (keyed explicitly by `owner_scope='public'`, `corpus_snapshot_tag`, `legal_regime`, and filter hash; never cache private cross-tenant answers).
  3. Route simple steps (query rewriting, formatting checks) to fast/low-cost model tier.
  4. Stream tokens via SSE to minimize perceived latency.
  5. Compact context windows to top 5–8 reranked chunks instead of stuffing huge raw PDFs into prompts.
