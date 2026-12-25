# NYVANTA — User Personas, Permissions & Workflows

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Related Docs** | [NYVANTA_PRD.md](./NYVANTA_PRD.md), [SECURITY_AND_PRIVACY.md](../security/SECURITY_AND_PRIVACY.md) |

---

## 1. Persona Overview

NYVANTA serves four distinct user roles implemented via strict Role-Based Access Control (RBAC):

| Role Identifier | Persona | Primary Context | Workspace Visibility |
| :--- | :--- | :--- | :--- |
| `student` | Law Student | Moot courts, coursework, exam prep | Own private cases + shared faculty exercises + public legal corpus |
| `faculty` | Law Faculty | Course design, mentoring, assessment | Own cases + assigned cohort submissions/traces + public legal corpus |
| `researcher` | Legal Researcher | Empirical/doctrinal analysis, brief prep | Own cases + shared team projects + public legal corpus |
| `admin` | Platform Administrator | Operations, corpus, AI governance | System-wide metadata, ingestion jobs, eval metrics, audit logs (private document bodies masked unless authorized) |

---

## 2. Detailed Personas

### 2.1 Law Student (`student`) — "Ananya"
- **Background:** 3rd–5th year LL.B. student preparing for national moot court competitions and criminal/constitutional law seminars.
- **Goals:**
  - Rapidly parse 20–80 page moot propositions and extract issues, facts, and statutory provisions.
  - Find authoritative Indian judgments and distinguish `IPC`/`CrPC`/`IEA` vs `BNS`/`BNSS`/`BSA` applicability.
  - Practice oral arguments against a challenging AI bench anytime without waiting for coaches.
  - Understand *why* an argument succeeded or failed using rubric-based feedback and cited authorities.
- **Pain Points:**
  - Commercial legal databases are expensive or restricted to campus terminals.
  - Generic AI chatbots invent plausible-sounding but fake SCC/AIR citations.
  - Static notes do not simulate hostile judicial questioning.
- **Key Workflows:**
  1. Upload moot proposition PDF → inspect extracted timeline & facts.
  2. Query legal corpus with regime filters → bookmark verified citations.
  3. Run courtroom simulation as Petitioner or Respondent → review rubric scorecard and citation checks.

### 2.2 Law Faculty (`faculty`) — "Prof. Kulkarni"
- **Background:** Associate Professor of Criminal & Constitutional Law teaching advocacy clinics and supervising moot teams.
- **Goals:**
  - Publish standardized problem sets/cases to student cohorts.
  - Audit student courtroom simulation transcripts and check whether citations were properly grounded.
  - Separate AI retrieval errors from student reasoning gaps via execution traces.
  - Track recurring conceptual weaknesses (e.g., conflating Section 302 IPC with Section 103 BNS or missing transitional savings clauses).
- **Pain Points:**
  - Manually evaluating dozens of practice moot rounds is unscalable.
  - Black-box AI feedback cannot be trusted for academic grading or coaching.
- **Key Workflows:**
  1. Create a faculty template case with verified evidence and statutory tags.
  2. Review completed student simulation runs and inspect `AgentExecution` citation logs.
  3. Export or annotate rubric evaluations with human comments.

### 2.3 Legal Researcher (`researcher`) — "Meera"
- **Background:** Academic researcher, policy fellow, or judicial clerk analyzing Indian appellate jurisprudence and legislative transitions.
- **Goals:**
  - Run precise hybrid (semantic + keyword) searches over Supreme Court/High Court judgments and central statutes.
  - Compare historical provisions (`IPC`, `CrPC`, `IEA`) with post-July 2024 equivalents (`BNS`, `BNSS`, `BSA`) while inspecting exact section provenance.
  - Extract structured metadata (dates, holdings, cited sections, evidence classifications) with zero hallucinated citations.
  - Audit source URLs, licenses, and retrieval dates for citation integrity.
- **Pain Points:**
  - Keyword-only search misses conceptually related precedents; pure vector search misses exact section numbers and case names.
  - Lack of provenance makes AI summaries unusable in academic papers.
- **Key Workflows:**
  1. Upload research dossier or judgment batch → run structured extraction.
  2. Execute filtered hybrid RAG queries with exact statutory regime filters.
  3. Inspect verbatim chunk excerpts, page coordinates, and provenance metadata before citing externally.

### 2.4 Platform Administrator (`admin`) — "Rohan"
- **Background:** Platform engineer / technical operations lead maintaining NYVANTA.
- **Goals:**
  - Manage user accounts, role assignments, and per-user LLM token/rate quotas.
  - Operate and monitor legal corpus ingestion pipelines (public datasets, India Code snapshots) and Celery workers.
  - Track AI reliability metrics (evaluation suite scores, citation correctness), latency, and cost per task.
  - Enforce security, prompt-injection protections, and audit compliance.
- **Pain Points:**
  - Silent corpus staleness or failed OCR jobs degrading retrieval quality.
  - Uncontrolled LLM spend during peak usage or infinite agent loops.
- **Key Workflows:**
  1. Monitor ingestion queue health and re-trigger idempotent failed jobs.
  2. Run evaluation benchmarks against candidate LLM/prompt versions before rollout.
  3. Review `AuditEvent` records, rate-limit violations, and cost dashboards.

---

## 3. Permission Matrix (RBAC)

| Capability | `student` | `faculty` | `researcher` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| Search public legal corpus | ✅ | ✅ | ✅ | ✅ |
| Create/manage own Cases | ✅ | ✅ | ✅ | ✅ |
| Upload private Documents to own Cases | ✅ | ✅ | ✅ | ✅ |
| Ask RAG Q&A over own Cases + public corpus | ✅ | ✅ | ✅ | ✅ |
| Run AI Courtroom Simulations on own Cases | ✅ | ✅ | ✅ | ✅ |
| Inspect own Agent Execution Traces | ✅ (summary) | ✅ (full) | ✅ (full) | ✅ (full) |
| Publish shared Case templates to cohort *(Post-MVP)* | ❌ | ✅ | ❌ | ✅ |
| View/annotate assigned Student Simulations *(Post-MVP)* | ❌ | ✅ | ❌ | ❌ |
| Approve/override extracted Facts (`human_verified`) *(Post-MVP)* | Own only | Own + cohort | Own only | ❌ |
| Trigger public Legal Corpus ingestion jobs | ❌ | ❌ | ❌ | ✅ |
| Manage Users, Roles, Quotas & Rate Limits | ❌ | ❌ | ❌ | ✅ |
| View Audit Events & System Cost Telemetry | ❌ | ❌ | ❌ | ✅ |
| Run AI Evaluation Suite / Manage Prompt Versions | ❌ | ❌ | ❌ | ✅ |
| Read private User Document content belonging to others | ❌ | Cohort submissions only | ❌ | ❌ (unless explicit support grant) |

---

## 4. Access-Control Principles

1. **Default-Deny:** Every endpoint except health checks and authentication explicitly checks both **role permission** and **resource ownership/tenant scope**.
2. **Least Privilege for Admins:** Administrators manage infrastructure, quotas, and metadata without blanket browsing of private user documents or simulation content.
3. **Retrieval-Time Enforcement:** Vector and keyword searches always inject mandatory SQL `WHERE` filters restricting results to `public` corpus records OR records owned by the authenticated user's workspace (`tenant_id`).
4. **Role Escalation Prevention:** Self-registration always assigns `student` (or `researcher` upon admin approval); `faculty` and `admin` roles require privileged assignment logged to `AuditEvent`.
