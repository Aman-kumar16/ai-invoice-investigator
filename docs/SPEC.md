# Product specification — V1 redesign

Status: agreed design baseline; implementation and runtime verification pending. This supersedes the earlier draft where decisions have changed. The application is an explainable Accounts Payable demo, not a procurement or payment system.

## Business data

- Seed shared suppliers, purchase orders, PO lines, goods receipts and email correspondence. Users can inspect these records, including PO lines and receipts. Creating or editing procurement records is outside V1.
- Supplier name is required; VAT ID and address are optional. Match by VAT ID when present, otherwise by name; never guess an ambiguous or unknown supplier. The existing proposal for manual supplier selection remains subject to workflow design.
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

- Validation can be pending, matched, exception, or failed. Approval can be pending, approved, or rejected. Investigation can be pending, completed, failed, or resolved. An invoice has at most one investigation.
- Use typed enums for finite lifecycle states and enforce allowed values in PostgreSQL (native enum or CHECK constraint). See DATABASE_SCHEMA.md.
- Reuse one PostgreSQL processing job per invoice. The job starts as `invoice_processing` for extraction and validation and can later be reused as `investigation` for AI evidence retrieval and investigation.
- When technical retries are exhausted, mark the job and its corresponding validation or investigation status as failed. Record technical error details exclusively on the job. Manual retry requeues the job and resets its retry counter.
- Retain existing session and Gemini usage tracking. Shared procurement and emails are read-only for demo users. Invoice history and related records are session-isolated.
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
- Define job stage/retry behaviour, human actions for exceptions, prior-billing reservation rules, session expiry/file cleanup, and validation result/evidence JSON contracts during their respective implementation phases. Do not silently drop charge information or historical billing requirements.
- Nine V1 scenarios are documented in docs/scenarios. Fresh PDF fixtures and sample catalogue are supplied; expected outcomes are separate and must never reach runtime processing.

## Scenario scope

- S03 uses sequential submissions in the same session, first invoice approved before the second. S08 uses the same PDF twice; exact duplicates cannot be approved.
- S07 includes invalid and missing PO variants.
- One job per invoice remains agreed; manual investigation requires a later execution phase after validation. Safe requeue/stage handling is pending API design.
- Unexpected freight is retained in `Invoice.additional_charges`; no separate charge table is required.
