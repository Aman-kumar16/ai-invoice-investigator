# Product specification — V1 redesign

Status: V1 workflow and frontend baseline. The application programming interface (API) and browser verification procedures are documented in the runbook and frontend README.

## Business data
- Seed shared suppliers, purchase orders, PO lines, goods receipts and email correspondence. Users can inspect these records, including PO lines and receipts. Creating or editing procurement records is outside V1.
- Supplier name is required; VAT ID and address are optional. V1 matches by VAT ID. Missing or incorrect VAT ID triggers an exception; supplier name may suggest candidates but never silently establish identity. Missing VAT ID is a V1 identification limitation, not necessarily an invalid invoice. Tax-number and richer supplier identification are deferred.
- A PO belongs to one supplier. Its internal ID is distinct from its unique business PO number. Keep currency, issue date and status; seeded orders are approved.
- A PO line has its own internal ID and a stable reference unique within the PO. Keep item name, quantity, unit of measure and unit price. The same item can occur on different lines. No product entity or product code. Never use row position for matching.
- A goods receipt is one received quantity for one PO line on one date. Derive PO and supplier through the line. Quantities use the PO line unit. No shipment grouping or unit conversion in V1.

## Invoice workflow
1. The upload control opens a catalogue of predefined synthetic PDFs instead of a local file picker. A user can preview a PDF and see its scenario description before submission.
2. The backend catalogue is a JSON file with sample name, description and storage path; PDFs live in private Supabase Storage. Submit the selected PDF through the generic invoice intake workflow. Scenario labels and expected outcomes never reach matching or investigation.
3. AI extracts invoice header and line fields. Retain the extracted claims and normalized values, not redundant raw extraction JSON. Store the original PDF reference and filename; document access is session-authorized through the backend.
4. Submission automatically starts extraction and validation; preview alone does not.
5. Deterministic validation identifies supplier, PO and PO lines, checks ownership, currency, quantities against ordered/received quantities and prior billing, unit prices, duplicates, invoice totals and unexpected charges. V1 assumes one PO per invoice and explicit PO line references in normal inputs. Missing or invalid references are exceptions, not invented links. Preserve unmatched records with nullable verified foreign keys.
6. Retain invoice-level additional charges in `Invoice.additional_charges` (JSONB, non-null, default empty array). Each entry contains `description` and `amount` in the invoice currency, excluding tax. Extract these separately from PO item lines, include them in net-total reconciliation and flag unexpected charges for investigation. For S09, retain the EUR 75 shipping charge; email evidence may explain it but does not automatically clear the exception.
7. Store structured validation findings (including extraction warnings) with expected/actual values and affected lines where applicable. Show them to the user. No separate warnings or raw extraction field.
8. Investigate discrepancies only on explicit user action, using controlled read-only tools. The Investigate button is unavailable for matched invoices and exact-duplicate-only exceptions. Show findings, evidence, recommendation and uncertainty. All invoices, including matched invoices, require human approval; no AI approval, PO mutation or payment. Record human resolution and significant lifecycle events.
9. Reopening an invoice shows persisted results without repeating processing. Refresh the UI after changes. Technical errors and retries belong to the job queue.

## Adaptive investigation
- Emails are independent shared business records in PostgreSQL, with message content, thread ID, supplier ID and optional known PO ID. A thread can contain messages without explicit PO references.
- Start with known PO links and exact PO references; retrieve associated threads. If evidence is insufficient, the AI chooses additional searches by supplier, item, date, keyword or discovered reference, and retrieves messages/threads and relevant procurement or billing records. Date filters are optional, not strict PO-to-invoice boundaries.
- The backend implements deterministic retrieval and enforces session/data access boundaries. The AI selects follow-up tools, interprets evidence, assesses relevance, and recommends an action with source IDs. Unknown relationships remain hypotheses; no invented evidence.
- Example: PO-004 has a price discrepancy. A linked email mentions quotation Q-784; a separate supplier thread without a PO number contains the authorized increase. The agent follows the quotation reference. Unrelated correspondence is not proof of approval.
- V1 supports emails only as additional correspondence evidence. No scenario-specific evidence bundles, vector database or live email integration.

## State and infrastructure
- Validation: pending, matched, exception, failed. Approval: pending, approved, rejected. Investigation: pending, completed, failed, resolved. One investigation per invoice.
- Use typed enums for finite lifecycle states and enforce allowed values in PostgreSQL (native enum or CHECK constraint). See DATABASE_SCHEMA.md.
- One reusable PostgreSQL processing job per invoice; job_type enum: invoice_processing, investigation. Worker dispatches by job_type. Retain existing session and Gemini usage tracking. Shared procurement and emails are read-only for demo users; invoice history and related records are session-isolated.
- Supabase PostgreSQL and private Storage, Render deployment, existing FastAPI/React infrastructure. No public deployment in this increment.

## Acceptance criteria — database and seed increment
- Migrations and ORM agree with DATABASE_SCHEMA.md; all required keys, uniqueness and nullable relationships are enforced.
- Seed suppliers, POs, lines, receipts and emails in dependency order using an explicit, manually triggered command. Data persists in PostgreSQL; application startup must never seed or reset the database. Re-running the seed is idempotent and does not duplicate receipts or overwrite conflicting records silently.
- Verify joins from receipt to PO line, PO and supplier; verify multiple lines per PO, multiple receipts per line, and repeated item names with distinct line references (constraint test).
- Verify emails with known PO links and emails with null PO links; retrieve full threads and cross-thread references without a scenario ID.
- Confirm session isolation for invoices and downstream records; preserve unmatched invoice data. The development/demo database may be recreated from the agreed schema; no legacy migration or backfill is required. Target database resets must be explicit.
- Record actual commands/results; no claim of successful execution until verified.

## Deferred / decisions still needed
- Product catalogue; shipment grouping; unit conversions; absent PO line reference matching; multiple POs per invoice; arbitrary uploads; manual recheck; multiple investigations; semantic search; contracts/live email integration; independent jobs/retries.
- Replacement invoice links are outside V1.
- Session expiry cleanup and file lifecycle are deferred. Corrective business updates and revalidation are high-priority V1.1. Continue Investigation, reversal of final decisions, external notifications and approval hierarchies are deferred.
- Nine V1 scenarios are documented in docs/scenarios. Fresh PDF fixtures and sample catalogue are supplied; expected outcomes are separate and must never reach runtime processing.

## Scenario scope
- S03 uses sequential submissions in the same session, first invoice approved before the second. S08 uses the same PDF twice; exact duplicates cannot be approved.
- S07 includes invalid and missing PO variants.

## Invoice processing API contract — approved
All routes use `/api/v1`.

| Method | Path | Purpose / success response |
|---|---|---|
| GET | `/invoice-samples` | 200: catalogue entries with sample ID, filename, scenario name and description |
| GET | `/invoice-samples/{id}` | 200: original sample PDF, `application/pdf`; preview does not submit |
| POST | `/invoices` | 202: submit `{ "sample_id": "<catalogue entry ID>" }`, return `{ "invoice_id": "<new invoice ID>" }` |
| GET | `/invoices` | 200: current-session invoice register, newest first |
| GET | `/invoices/{id}` | 200: invoice details, lines, validation findings, job status, investigation results, recorded audit history and review eligibility |
| GET | `/invoices/{id}/document` | 200: backend retrieves private PDF and returns `application/pdf` after session authorization |
| POST | `/invoices/{id}/retry` | 202: requeue failed job, no request body; reset attempts and relevant phase to pending |
| POST | `/invoices/{id}/investigate` | 202 and `{"invoice_id":"…"}`: start the one allowed investigation |
| POST | `/invoices/{id}/decision` | 200 and `{"invoice_id":"…","approval_status":"…"}`: record a human action |

Register fields: id, invoice_number, supplier_name, gross_amount, currency, validation_status, approval_status, created_at and processing_status. Detail returns persisted claims, verified links, lines, charges, validation results, job and investigation state. Preserve nullable fields and decimal precision with JSON strings for monetary and quantity values. Use 404 for inaccessible invoices, 409 for conflicting workflow transitions, and 422 for invalid request fields. Retry a failed job in its current stage. Sample ID is resolved at intake and never becomes invoice business data or model input. Create invoice and initial job atomically. Document access streams the PDF through the backend.

Invoice detail exposes `audit_events` in chronological order with event ID, event type, timestamp and recorded details such as a decision reason. It also exposes `review.can_investigate`, `review.approval_reason_required` and `review.approval_block_reason`. A null approval block reason indicates current eligibility. The action endpoints recheck the same rules under the workflow locks, including current billing limits. Both fields are accessible only to the invoice's session.

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Storage as Supabase Storage
    participant DB as PostgreSQL
    participant Worker
    participant Gemini
    User->>API: GET invoice-samples
    User->>API: GET invoice-samples/{id}
    API->>Storage: Read PDF
    Storage-->>API: PDF
    API-->>User: PDF preview
    User->>API: POST invoices (sample_id)
    API->>DB: Create invoice + job atomically
    API-->>User: 202 + invoice_id
    Worker->>DB: Claim invoice_processing job
    Worker->>Storage: Read PDF
    Worker->>Gemini: Extract claims
    Gemini-->>Worker: Structured claims
    Worker->>DB: Load business facts and prior billing
    Worker->>Worker: Deterministic validation
    Worker->>DB: Persist results + complete job atomically
    User->>API: GET invoices/{id}
    API-->>User: Persisted status and findings
```

## Deterministic validation — approved rules
- Run all applicable checks; report every discrepancy together. Skip dependent checks when facts are unavailable, rather than inventing values.
- Supplier: VAT ID exact match; missing/incorrect VAT ID is an exception. Name may suggest candidates but requires clarification. Never select ambiguously named suppliers automatically.
- PO: exact business PO reference; verify ownership by the matched supplier. Missing/invalid PO or ownership mismatch is an exception. AI may later suggest a correct PO or supplier; supplier clarification is required.
- PO line: match stable reference within verified PO, never row position. Compare item names by normalized words, ignoring case, punctuation, word order and the English articles “a”, “an” and “the”. Different item words or model numbers are exceptions. V1 does not infer synonyms.
- Currency: mismatch is an exception; no conversion. Price and quantity checks use exact decimal comparison with appropriate monetary rounding; no configurable tolerances in V1.
- Quantity: compare cumulative billing against both ordered and received quantities. Fully matched pending invoices reserve quantity, and approved invoices consume quantity even when approved after an investigation. Exceptional pending invoices do not reserve. Rejection releases reservations. Include references to prior invoices, quantities and approval states. Validation and approval serialize competing claims on the same session row and exclude the current invoice from prior billing.
- Duplicate: same supplier and invoice number within session; retain the duplicate submission, reference original invoice and its status; block duplicate approval. No AI for duplicate-only exceptions.
- Monetary checks: line net = quantity × unit price; invoice net = sum of line net amounts + additional charges; gross = net + tax; verify tax against applicable invoice tax rates using monetary rounding. Unexpected charges remain exceptions even if email evidence explains them. If charge tax treatment is ambiguous, report the limitation rather than assuming a rate.
- Missing mandatory business information after successful extraction is a validation exception. Unreadable PDF or extraction execution failure is a technical failure. Never fabricate missing values.

## Validation result contract — approved
Store a JSON array of checks in `Invoice.validation_results`. Example:

```json
[
  {"check":"unit_price","status":"failed","message":"Invoice price exceeds agreed PO price.","expected":"800.00","actual":"850.00","invoice_line_id":"IL-001","purchase_order_line_id":"PL-001"}
]
```

Check status: `passed`, `failed`, `skipped`. Persist successful checks as well as discrepancies and extraction warnings. Include relevant record references and expected/actual values where applicable (not invented when unavailable); cumulative billing and duplicate findings reference prior invoices. Overall invoice validation status is separate from individual check status: `pending`, `matched`, `exception`, `failed`. The frontend can display a summary and expandable details.

## Job execution and retries — approved
- PostgreSQL is the only persistent job queue; no Redis, Kafka or additional in-memory queue. One job row per invoice with explicit job_type.
- Retry Gemini timeouts/transient failures and temporary storage failures. Maximum three retries after the initial attempt. Exponential backoff with jitter; respect Retry-After. Defer rate-limited work until permitted; configured quota waiting does not consume retry attempts. Invalid credentials/configuration fail immediately; business discrepancies do not retry.
- Enforce configurable Gemini per-minute and daily request caps across workers using GeminiUsage. Do not hardcode a provider quota; count actual model requests, not just invoices.
- On retry exhaustion or permanent failure mark job and relevant phase failed atomically; technical error details stay in ProcessingJob. Manual retry only after failure, reset attempts and phase to pending. A later manual investigation reuses the same job with job_type=investigation, not extraction replay.
- Guard atomic claiming and completion against concurrent/stale workers, including retry-counter reset and stage reuse. Claim identity mechanism and exact lease/backoff timing are implementation decisions, not finalized schema changes; report any required schema adjustment before applying it.

## Investigation and human review contract

Investigation requires completed validation with an eligible exception and pending approval. Exact-duplicate-only exceptions are ineligible. Starting creates the investigation and requeues the same job as `investigation` with zero attempts. Stale claims cannot update the investigation after lease expiry, retry, or stage change. Detail returns status, findings grouped by discrepancy, evidence with record references and excerpts, recommendations with reasoning, and resolution notes and time once available. Findings carry limitations, contradictory evidence and unresolved questions.

Retrieve direct PO, receipt, session billing and supplier mail evidence first. The model may request additional searches with validated arguments. Search loops stop on sufficient evidence, exhausted calls, or no new evidence. The configurable budget is one to three Gemini requests per attempt, with the last reserved for synthesis. Evidence retrieval uses read-only SQL transactions. Invoice history is scoped to the invoice session, and email to the verified supplier. Match references and exact quotes against retrieved records. Findings separate deterministic discrepancies, model interpretations and source excerpts. Missing or unverifiable citations produce an unresolved finding. Email content is untrusted. Model recommendations cannot invoke decisions, communications or business writes.

Decision bodies contain `action` (`approve`, `reject`, or `escalate`) and optional `reason`. Reasons are mandatory for exception approval, rejection, and escalation.

| Condition | Approval |
|---|---|
| Fully matched | Allowed after a current billing check |
| Price mismatch or unexpected charges | Allowed only after completed investigation, with a reason and a current billing check |
| Missing receipt, quantity mismatch or cumulative overbilling | Blocked |
| Missing or invalid PO, supplier mismatch, or currency mismatch | Blocked |
| Exact duplicate or any unclassified exception | Blocked |

Any blocking discrepancy overrides an approvable discrepancy. A decision and its audit event commit together. Approval and rejection are irreversible and resolve completed investigations without overwriting validation findings. Escalation leaves approval pending and completed investigations unresolved. If rejection is recorded during an active investigation, a successful result is saved as resolved with the recorded reason.

## Backend acceptance criteria
- Retain the verified seven procurement endpoints; use approved Python package structure with validation and billing inside invoices and centralized jobs/queue.py. No forced class/repository layers.
- Implement the seven invoice endpoints and real V1 runtime wiring. Use PostgreSQL integration tests and controlled Gemini/storage responses. Test session isolation, document access, submission atomicity, status transitions, retries, quota deferral, duplicate submissions, partial billing, concurrent billing safety, amount reconciliation, and all applicable deterministic outcomes for the eleven PDFs/nine scenarios. Do not claim live Gemini extraction was tested if substitutes were used.
- Validate that application restart preserves seed and runtime data without reseeding. Verify adaptive retrieval, model budgets, untrusted evidence, session isolation, investigation retry and stale claims, decision policy, concurrent approval, audit rollback and escalation. Exercise external-provider seams with controlled responses and report live integration verification separately.
- Report actual test commands/results, failures, and any unresolved implementation decisions before proceeding.

## Newly deferred enhancements
Configurable matching tolerances; tax-number and multi-attribute supplier identification (including duplicate names); currency conversion. Track as future project tickets; creation of these additional tickets is not part of this document update.
