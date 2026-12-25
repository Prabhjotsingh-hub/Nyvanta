# NYVANTA — Risk Register

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Scoring Scale** | Probability / Impact: `Low` (1), `Medium` (2), `High` (3), `Critical` (4) |
| **Review Cadence** | Updated at the end of every phase gate |

---

## Risk Matrix

| ID | Category | Risk Description | Prob. | Impact | Severity | Mitigation Strategy | Owner |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| **R-01** | AI Reliability | **Hallucinated citations or fabricated case law** presented as authoritative Indian precedent. | High | Critical | **Critical** | Strict source-grounded prompts; mandatory chunk-ID citations; post-generation citation verifier; explicit abstention on low retrieval scores; golden-set regression tests. | AI Lead |
| **R-02** | Legal / Data | **Dual-regime confusion** between `IPC`/`CrPC`/`IEA` and `BNS`/`BNSS`/`BSA` (effective `2024-07-01`) or ignoring repeal/savings clauses. | High | High | **High** | Explicit `legal_regime` enum on all records; temporal filtering based on incident/pending dates; UI warning badges when comparing across regimes; never rely on unverified LLM memory for section mappings. | Legal Data Lead |
| **R-03** | Legal / Ethics | **Users mistaking NYVANTA for actual legal advice** causing real-world harm or liability. | Medium | Critical | **High** | Persistent educational-use disclaimers; clear non-lawyer positioning; prohibit automated court filings; refuse binding-opinion prompts. | Product Owner |
| **R-04** | Legal / IP | **Copyright or ToS violation** from scraping paywalled/restricted portals (SCC, Manupatra, CAPTCHA-gated portals). | Low | Critical | **High** | Strictly ingest CC-BY-4.0 open datasets (AWS Open Data SC/HC) and carefully vetted official snapshots; zero scraping of paywalled databases or CAPTCHA bypassing. | Legal Data Lead |
| **R-05** | Security | **Cross-tenant data leakage** via shared `pgvector` index or missing ACL predicates in hybrid search. | Low | Critical | **High** | Mandatory `owner_scope`/`tenant_id` SQL filter injected in repository layer (never optional); automated cross-tenant negative integration tests in CI. | Security / Backend Lead |
| **R-06** | Security | **Prompt injection via uploaded PDFs** hijacking Judge/RAG agents or exfiltrating system prompts/other data. | Medium | High | **High** | Treat all retrieved text as untrusted data inside delimited XML/JSON blocks; strip executable instructions; no direct tool-calling privileges for raw user document content; prompt-injection test suite in Phase 10. | AI / Security Lead |
| **R-07** | Security | **Malicious or malformed file uploads** (disguised executables, zip/PDF bombs, oversized files). | Medium | High | **High** | Strict MIME + magic-byte inspection; max file size (25 MB) & page count cap; sandboxed worker parsing with timeouts; store under UUID/SHA-256 keys outside web root. | Backend Lead |
| **R-08** | Data Quality | **Poor OCR quality on scanned Indian judgments/FIRs** degrading retrieval and fact extraction. | High | Medium | **Medium** | Detect sparse text per page before invoking Tesseract OCR; persist `ocr_confidence`; warn users when citing low-confidence (`< 0.70`) pages. | Backend / AI Lead |
| **R-09** | Cost / Abuse | **Runaway LLM API spend** from infinite LangGraph loops, long PDFs, or abusive traffic. | Medium | High | **High** | Hard `max_turns`, `max_output_tokens`, and per-simulation token budgets; Redis rate limiting per user; cost logging in `agent_executions`; daily budget alert thresholds. | Backend / Ops Lead |
| **R-10** | Architecture | **Long-running worker failures or timeouts** losing multi-turn courtroom simulation state. | Medium | Medium | **Medium** | Persist LangGraph checkpoints in PostgreSQL after every node; `paused_recoverable` state + explicit `/resume` endpoint; idempotent Celery tasks. | Backend Lead |
| **R-11** | Architecture | **Scope creep / over-engineering** (premature microservices, voice UI, fine-tuning) stalling MVP delivery. | High | High | **High** | Enforce [MVP_SCOPE.md](../product/MVP_SCOPE.md) and sequential Phase 0–12 gates; modular monolith with PostgreSQL as single source of truth. | Principal Architect |
| **R-12** | Licensing | **PyMuPDF (`fitz`) AGPL licensing implications** if NYVANTA is ever distributed commercially without commercial license. | Low | Medium | **Low** | Acceptable for educational/portfolio research; abstract PDF extraction behind `PDFExtractor` interface so `pdfplumber`/`pypdf` swap remains straightforward if needed. | Principal Architect |
| **R-13** | Evaluation | **Overfitting to weak/synthetic evals** ("sounds convincing" bias instead of factual accuracy). | Medium | High | **High** | Build human-reviewed golden dataset with negative/abstention cases; separate automated proxy metrics from human-validated accuracy; never report targets as measured results. | AI Lead |
| **R-14** | AI Vendor | **Provider API outages, deprecations, or rate limits** breaking core workflows. | Medium | Medium | **Medium** | Thin `LLMProvider` abstraction supporting fallback providers & local OpenAI-compatible endpoints; exponential backoff retries with bounded timeouts. | AI / Backend Lead |
