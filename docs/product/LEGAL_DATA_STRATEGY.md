# NYVANTA — Legal Data Strategy (India)

| Field | Value |
| :--- | :--- |
| **Document Version** | `0.1.0-phase0` |
| **Last Updated** | 2026-12-26 |
| **Jurisdiction Focus** | India |
| **Guiding Rule** | Public accessibility ≠ unrestricted scraping or commercial reuse. Never fabricate judgments, citations, or statutory text. |

---

## 1. Strategic Objectives

NYVANTA requires a **defensible, provenance-tracked, legally compliant** Indian legal corpus capable of supporting:
1. Accurate retrieval over Supreme Court (and later High Court) jurisprudence.
2. Authoritative statutory lookup spanning **both historical and current criminal codes**.
3. Full document provenance (`source_name`, `source_url`, `license`, `retrieved_at`, `checksum_sha256`, `version_tag`).

---

## 2. Authoritative Sources Evaluation

| Source | Content Type | Access Method | Licensing / Reuse Assessment | Metadata Quality | NYVANTA Adoption |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **AWS Open Data: Indian Supreme Court Judgments** (maintained by Dattam Labs; sourced from eCourts) — `s3://indian-supreme-court-judgments` ([registry page](https://registry.opendata.aws/indian-supreme-court-judgments)) | Supreme Court judgments (1950–2025, bi-monthly updates), English + regional PDFs | Anonymous S3 CLI/SDK (`--no-sign-request`), `ap-south-1` | **CC-BY-4.0** (attribution required; open reuse permitted under license terms) | **High** — JSON raw metadata + columnar Parquet structured metadata | **Primary MVP Judgment Source** (curated subset first, e.g., constitutional & criminal landmarks) |
| **AWS Open Data: Indian High Court Judgments** (Dattam Labs; sourced from eCourts) — `s3://indian-high-court-judgments` ([registry page](https://registry.opendata.aws/indian-high-court-judgments)) | Judgments across 25 High Courts (quarterly updates), PDF/tar archives | Anonymous S3 CLI/SDK (`--no-sign-request`), `ap-south-1` | **CC-BY-4.0** (attribution required) | **Medium–High** — JSON + Parquet structured metadata; quality varies by High Court | **Post-MVP Expansion** (Phase 12) |
| **India Code** ([indiacode.nic.in](https://www.indiacode.nic.in)) | Central & State Acts, subordinate legislation, historical/repealed Acts | Official web portal (manual/curated downloads; verify terms before any automated fetching) | Official government portal; verify copyright/GODL-India terms before bulk redistribution. Avoid aggressive automated scraping. | **High** — Official enacted text, Act numbers, commencement info, amendments | **Primary Statutory Reference** (curated, checksummed snapshots for MVP core Acts) |
| **Supreme Court of India / eSCR** ([sci.gov.in](https://www.sci.gov.in)) | Electronic Supreme Court Reports (official reported judgments with headnotes) | Official web portal | Publicly viewable; **do not** assume unrestricted bulk scraping or redistribution of editorial headnotes without reviewing portal terms. | **Very High** — Official citation, bench, date, headnotes | Reference / manual verification only; prefer CC-BY-4.0 AWS dataset for bulk ingestion |
| **eCourts Judgments & Orders Portal** ([judgments.ecourts.gov.in](https://judgments.ecourts.gov.in)) | Searchable SC and HC judgments/orders (NIC / e-Committee) | Web search portal (CAPTCHA/rate controls apply) | Public access portal; automated scraping must **not** bypass CAPTCHAs or portal restrictions. | **Medium–High** — Case number, court, decision date, Act references | Reference / manual verification only |
| **User-Uploaded Case Materials** | Moot propositions, FIRs, pleadings, judgments uploaded by users | Authenticated NYVANTA Upload API | User retains responsibility for upload rights; strictly isolated per tenant/workspace (`visibility = 'private'`). | **Variable** — Requires structured extraction + optional OCR | **Core MVP Input** |

---

## 3. Statutory Transition Strategy: Old Codes vs. New Criminal Laws

India's criminal justice framework underwent a historic replacement effective **1 July 2024**:

| Colonial-Era / Historical Code | Replacement Code (Effective `2024-07-01`) | Legal Domain | Repeal & Savings Provision |
| :--- | :--- | :--- | :--- |
| **Indian Penal Code, 1860 (`IPC_1860`)** | **Bharatiya Nyaya Sanhita, 2023 (`BNS_2023`)** | Substantive criminal law (offences & punishments) | **Section 358, BNS** — repeals IPC while saving prior operation, accrued liabilities, penalties, and pending proceedings for pre-commencement offences. |
| **Code of Criminal Procedure, 1973 (`CRPC_1973`)** | **Bharatiya Nagarik Suraksha Sanhita, 2023 (`BNSS_2023`)** | Criminal procedure (arrest, bail, FIR, trial, appeals) | **Section 531, BNSS** — repeals CrPC; Section 531(2)(a) preserves pending appeals, applications, trials, inquiries, and investigations under CrPC. |
| **Indian Evidence Act, 1872 (`IEA_1872`)** | **Bharatiya Sakshya Adhiniyam, 2023 (`BSA_2023`)** | Law of evidence (oral, documentary, electronic records) | **Section 170, BSA** — repeals IEA; Section 170(2) preserves pending proceedings, trials, inquiries, investigations, and appeals under IEA. |

### How NYVANTA Models Dual-Regime Accuracy

1. **Mandatory Regime Enum:** Every statutory `LegalSource`, `Case`, `Evidence` record, and retrieval `Chunk` carries a `legal_regime` field:
   - `PRE_2024_CODES` (`IPC_1860`, `CRPC_1973`, `IEA_1872`)
   - `POST_2024_CODES` (`BNS_2023`, `BNSS_2023`, `BSA_2023`)
   - `CONTINUING_GENERAL` (e.g., Constitution of India, Indian Contract Act, CPC)
   - `DUAL_APPLICABILITY` (transitional cases or comparative analyses spanning `2024-07-01`)
2. **Temporal Metadata Fields:** Statutes store `enacted_date`, `effective_from`, `repealed_on` (nullable; `2024-07-01` for IPC/CrPC/IEA), and `savings_clause_ref`.
3. **Never Silently Substitute Sections:** If a case's `incident_date` or `pending_as_of_date` is before `2024-07-01`, the system defaults to `PRE_2024_CODES` and flags any `POST_2024_CODES` reference as *comparative/not directly governing unless verified*. Conversely, post-`2024-07-01` offences default to `POST_2024_CODES`.
4. **Verified Cross-Walk Table (Post-MVP / Curated):** Any IPC↔BNS, CrPC↔BNSS, or IEA↔BSA correspondence entry must cite its official Act text or Ministry/gazette mapping and carry a `verification_status` (`verified` vs `needs_review`). Never rely on unverified LLM memory for section-number equivalence.
5. **Note on Partial/Delayed Notifications:** Statutory commencement exceptions (such as specific sub-sections whose commencement is separately notified, e.g., BNS hit-and-run sub-section notifications) must be tracked at the **provision level** (`provision_status`) rather than assuming blanket activation of every sub-section on the same date.

---

## 4. Document Provenance & Versioning Policy

Every document ingested into NYVANTA's public corpus must persist:
- `source_name` (e.g., `aws-open-data-sc-judgments`, `india-code`)
- `source_url` (exact S3 URI or official page URL)
- `license` (e.g., `CC-BY-4.0`, `gov-portal-reference`)
- `attribution_text` (displayed in UI footer/citation card when required by license)
- `retrieved_at` (UTC timestamp)
- `content_sha256` (tamper-evident hash)
- `version_tag` (e.g., `as-enacted-2023`, `amended-2024-07-01`, `corpus-snapshot-2026-12`)
- `ingestion_status` (`pending`, `indexed`, `superseded`, `revoked`)

---

## 5. Data Quality & Anti-Fabrication Controls

1. **Zero Synthetic Law Rule:** Test fixtures may use clearly labeled fictional moot propositions (`[FICTIONAL_FIXTURE]`), never invented Supreme Court citations masquerading as real case law.
2. **OCR Confidence Tracking:** Scanned judgments processed through OCR record per-page confidence scores. Low-confidence pages (`< 0.70`) are flagged in metadata so retrieval/UI warns users to verify against the source PDF.
3. **Deduplication:** Canonical judgment keys (`court + case_number + decision_date`) + `content_sha256` prevent duplicate chunks from skewing retrieval ranking.
4. **Data Retention & Takedown:** If a source correction, privacy redaction order, or takedown request occurs, the corresponding `LegalSource` and its derived `RetrievalChunk` rows can be soft-revoked (`is_active = false`) immediately while preserving audit history.
