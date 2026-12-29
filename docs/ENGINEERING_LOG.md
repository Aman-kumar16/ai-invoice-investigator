# Engineering log

## V1 incident — Gemini rejects investigation synthesis

- **Impact.** The investigation failed at the final Gemini call. The workbench displayed “Gemini rejected the request.” The Gemini console reported HTTP 400 Bad Request.
- **Confirmed root cause.** The tool declarations passed a live probe. A separate probe using the original final response schema reproduced the HTTP 400 on `gemini-3.5-flash-lite`. Gemini reported that the schema produced too many states for its structured output decoder. The schema had nested arrays with item limits and strings with length limits. The earlier mocked provider tests exercised application behavior and did not check whether Gemini would accept that schema.
- **Resolution.** Commit `4e4f2a5` removed the length and item-count constraints from the schema sent to Gemini. The response still has the same required fields and types. The worker applies the original validation rules to the returned data before using it.
- **Verification.** Gemini accepted the simplified schema and its synthetic response passed local validation. All 98 backend unit tests passed. The local worker was rebuilt, and the reporter confirmed that investigation worked after the fix.
- **Diagnostics.** The worker logs the HTTP status and a safe error category for future request rejections. For this failure, look for `HTTP 400 (schema too complex)`. [Worker log command](V1_DATABASE_RUNBOOK.md#run-the-v1-api-and-invoice-worker-locally)

## Decisions and lessons

| What we decided | Why and when to revisit |
| --- | --- |
| Run the web application programming interface (API) and worker as separate processes from one backend package. Keep records, documents, and jobs in PostgreSQL. | Uploads return while the worker handles slow calls. Storing files with the invoice makes session cleanup simple. Consider object storage if file volume starts to burden the database. |
| Use exact, deterministic rules for matching. Use Gemini for text extraction and evidence-based advice. Keep decisions with the reviewer. | A mismatch must be explainable. The model can help interpret evidence, and the worker verifies citations. A new matching tolerance needs a business rule. The current workflow supports one purchase order per invoice. |
| Give each ready session a turn and process its oldest ready job. Share Gemini caps through PostgreSQL. | A single first-in, first-out queue let one visitor's batch delay everyone else. Redis or Kafka would add a service and still need a fairness policy. Revisit a broker if measured queue load warrants it. |
| Defer a job when the minute cap blocks its first call. Stop at the daily cap. | The work can wait safely before the first call. A partially completed investigation needs saved progress to resume without repeating requests. That remains a separate decision. |
| Validate against one checked-in synthetic dataset and keep live scores separate from offline regression tests. | Mocked calls let us test failures and recovery without spending provider quota. Live results cover the known cases and cannot establish accuracy on unseen invoices. |

**What went wrong during development.** A missing runtime dependency stopped the worker in Docker. A two-column PDF joined the invoice number to an adjacent address, so we corrected how PDF text boundaries are preserved. In case 21, the investigator initially stopped on the same step that requested evidence. We corrected that transition and confirmed a live run could recover from a Gemini HTTP 503 and cite the authorized decision. See the [evaluation results](DEVELOPMENT_RESULTS.md).

**Current public demo.** Visitors can upload synthetic documents or use built-in sample cases. The app is deployed on Render with Supabase PostgreSQL; see the [deployment guide](DEPLOYMENT.md). Hosted smoke checks covered XML intake, PDF extraction, an evidence investigation and session isolation. Recovery after restarting the live backend while a job is active has not been checked. A per-session daily Gemini allowance and investigation checkpoints after a provider call remain open.

**Next version: explain uploads in the interface.** Tell visitors which formats work, what fields the app looks for, and why an unfamiliar supplier or purchase order can lead to review. Offer the sample cases alongside their own uploads. If supplier onboarding becomes useful, consider a reviewer-confirmed draft from extracted fields in an isolated demo session. A supplier draft alone cannot supply an approved order or a receipt. Keep the current review outcome until those records can be verified.

<details>
<summary>Development history by milestone</summary>

The dated entries record the project as it stood at each milestone.

## 23 December 2026 - Invoice intake

We kept the first release to five tables. Original uploads live in PostgreSQL behind the invoice record so expiry removes the binary with the session. A separate object store would require coordinated cleanup. Revisit this choice if volume grows. Processing jobs use leases, a bounded retry count and row locking so model calls happen outside database transactions. A later milestone will add separate investigation and approval state.

The shared invoice schema accepts structured XML or a model transcription of text PDF content. XML is limited to 5,000,000 bytes. Unknown suppliers and missing fields trigger review warnings. We seed one synthetic supplier. The sample cases share a PDF and have different evidence for a later milestone. The application cannot access evaluation labels through its sample mount.

A container smoke test identified an HTTP client dependency missing from the runtime environment. Moving httpx into the runtime lock resolved the worker startup failure.

Verified locally with Docker Compose and PostgreSQL 17. The KoSIT 01.01a UBL and CII examples returned invoice 123456XX and the same gross total. A real Edge browser upload persisted across reloads. A second session received a 404 for the first session's invoice. Gemini returned INV-DEMO-001, SUP-001 via supplier matching, and EUR 1,428.00 for the sample. This is a smoke test, not an accuracy estimate. Hybrid invoice tests use generated fixtures. Public deployment and full compliance testing remain open.

## 23 December 2026 - Three-way matching

A purchase order and its lines are shared immutable demo records. Each goods receipt row references an order line. The application stores a matching snapshot with the invoice so the register and detail view agree after a reload. The job state remains independent. This keeps the initial implementation simple while investigation and resolution are pending.

The first version uses the fixtures' exact prices and units. For each line, sum the invoice quantities, then compare with the smaller of ordered and received quantities less prior matches in this session. A PostgreSQL order lock serializes concurrent checks. A held or uncertain invoice does not consume quantity. Approval, duplicates, multi-order allocation, external billing history, allowances and price basis conversions remain outside this increment. A description difference or inconsistent amount requires review. Net price differences use the invoiced quantity and are displayed to cents for the euro demo.

The two development PDF scenarios share procurement data. The matching algorithm does not read email evidence or answer labels. The second synthetic order provides a missing-receipt case. Browser checks against PostgreSQL verified a EUR 200 price hold on the first PDF, a quantity hold, a missing receipt and a partial match. The price hold persisted on reload.

## 23 December 2026 - Evidence investigation

The user starts a separate investigation for a held invoice. A unique invoice key and row locking prevent duplicate submissions. A worker claims the request, prepares a session-scoped evidence snapshot and closes the transaction before calling Gemini. Expired sessions discard late results and cascade-delete investigation rows. Stalled requests fail after five minutes without automatic replay because the provider may already have charged for a call.

The model can request any of four read-only groups within the snapshot. It receives only requested groups, never database access, document paths, case answers or arbitrary search parameters. Order and receipt records come from the matching database. History uses earlier matched invoices in the same session and order. The only correspondence source is the server-selected sample. Uploaded filenames cannot select a case.

The adapter permits two tool selection rounds followed by one structured classification. Each call has a 25-second timeout and a maximum serialized data payload of 16,000 bytes. Output limits are 1,024 tokens per retrieval round and 1,536 for classification. Worker metrics include model, elapsed time, token counts when supplied and allowlisted tool names. There is no global spend limit yet.

The server checks cited identifiers and price decision excerpts against retrieved records. The model classifies the evidence and code selects bounded advisory wording. An exact quotation alone cannot establish that its interpretation is correct. Missing, unsupported or conflicting evidence requires human review. Live synthetic checks returned a procurement amendment recommendation for A and a supplier correction for B, both with the order and corresponding email. This does not measure real-world accuracy. The matching hold stays independent. Contracts, general mailbox search, re-investigation after changes and recorded human decisions are outside this increment.

## 24 December 2026 - V0.3 module boundaries

The web application and background worker keep their original entry points. We split HTTP handling, invoice processing, deterministic matching, investigation and job execution along existing responsibilities. Shared provider configuration, session-scoped invoice lookups and sample selection remove duplication. A single set of relational models avoids parallel table definitions and preserves migration history. We deferred a generic repository framework because the modules have different query and locking needs.

On the frontend, the register hook owns polling, submission and stale response handling. Feature components render the results. The [code walkthrough](CODE_GUIDE.md) maps the paths. The original OpenAPI document and generated TypeScript definitions were unchanged after the move. Regression tests passed with SQLite and a disposable PostgreSQL 17 database. Mocked provider tests do not establish live model accuracy.

## 24 December 2026 - Human review and resolution

The application programming interface (API) accepts review commands at `POST /api/v1/invoices/{id}/review`. Validation, investigation and human decisions have separate lifecycles. The server locks the session invoice before applying a decision. A queued or running investigation permits notes only. Rejection releases reserved quantity. Revalidation uses the existing order lock, excludes the current invoice and records both matching snapshots. Approval requires a match.

The reviewer records a recipient and reason. A simulated response can then apply a predefined price of 120 euros per unit for sample A or a two-unit receipt for order PO-002. The invoice stores the response type so later rechecks use the same snapshot. Invoice-level snapshots keep synthetic scenarios independent within one session. We deferred shared order revisions and automatic rechecks of related invoices. Existing investigation results remain historical and are never automatically rerun.

A corrected upload uses the optional `replaces` query parameter. We keep the original open until processing succeeds to avoid losing an actionable exception on a malformed upload. Reviewers verify the relationship manually. A replacement has its own validation and approval state. Rejected, approved and superseded records accept notes only.

Migration 0005 defaults existing invoices to pending review without inventing historical events. Audit entries are appended in the same transaction as each change. The two-hour session cleanup removes linked records and history. Events identify the system or anonymous reviewer. Authenticated attribution, tamper-proof storage, external routing, additional discrepancy detectors and payment remain outside this demo.

## 24 December 2026 - Remaining invoice exceptions

We keep exact prices and quantities. A tolerance needs an approved business rule. The current demo orders authorize no extra charges. Both supported invoice formats, Universal Business Language (UBL) and Cross Industry Invoice (CII), carry charge indicators. We read explicit fees and avoid adding header summaries a second time. Discounts, unsupported adjustments and inconsistent amounts require review. For text Portable Document Format (PDF) files, model transcription can miss fees. Old stored invoices have empty fee lists until resubmitted.

We compare invoice numbers without regard to letter case for a known supplier across the session. A matched invoice takes precedence. Among held invoices the earlier upload takes precedence, so two holds cannot block each other forever. Intake already locks the session during persistence. Revalidation checks current decisions and billing again. A linked correction ignores its immediate original. False positives are possible when suppliers reuse numbers. We do not infer duplicates from similar amounts or descriptions.

Missing order references and references without an approved order for the identified supplier are explicit exceptions. Unknown suppliers and currency mismatches still require review. For order, fee and duplicate holds, a local check shows the recorded evidence and next steps. It works without an order or model key. Mixed cases follow this same path and leave other discrepancies to the reviewer. Separate browser sessions keep the two price scenarios independent. Contract retrieval, multiple orders per invoice, external billing history and measured model quality remain open.

</details>
