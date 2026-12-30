# V1 specification

## Intake and access

The catalogue lists predefined synthetic Portable Document Format (PDF) files. Preview is read-only. Submission creates an invoice and its queued job in a single transaction. The worker extracts claims from the private Storage object. The Storage client limits reads to 5 MiB. Scenario expectations stay in the test dataset.

The application programming interface (API) uses an anonymous two-hour session cookie. Invoice reads, document downloads, investigations, and decisions are scoped to that session. Catalogue and procurement reads are shared. Cross-site POST requests with a cross-site fetch header are rejected.

## API

All paths below start with `/api/v1`. The running service publishes its response schemas at `/docs` and `/openapi.json`.

| Method and path | Contract |
| --- | --- |
| GET `/invoice-samples` | List sample IDs, names, descriptions, and filenames. |
| GET `/invoice-samples/{sample_id}` | Preview the catalogue PDF. |
| POST `/invoices` | Accept `{"sample_id":"s01"}` and return the new `invoice_id` with 202. |
| GET `/invoices` | List this session’s invoices, newest first. |
| GET `/invoices/{invoice_id}` | Return claims, verified links, lines, charges, checks, job, investigation, chronological audit events and review eligibility. |
| GET `/invoices/{invoice_id}/document` | Return the original PDF after session authorization. |
| POST `/invoices/{invoice_id}/retry` | Requeue a failed job in its current stage. Returns 202. |
| POST `/invoices/{invoice_id}/investigate` | Queue the one permitted investigation. Returns 202. |
| POST `/invoices/{invoice_id}/decision` | Record `action` and optional `reason`. Return `invoice_id` and `approval_status`. |
| GET `/suppliers`, `/suppliers/{supplier_id}` | Read supplier records. |
| GET `/purchase-orders`, `/purchase-orders/{purchase_order_id}` | Read orders. The list optionally accepts `supplier_id`. |
| GET `/purchase-orders/{purchase_order_id}/lines` | Read the lines of an order. |
| GET `/purchase-order-lines/{purchase_order_line_id}/goods-receipts` | Read receipts for one order line. |
| GET `/goods-receipts` | List receipts. Optionally filter by `purchase_order_id`. |

Inaccessible invoices return 404. Conflicting actions return 409 and invalid request fields return 422. PDF reads can return 503 when Storage is unavailable. Money and quantities are serialized as decimal strings. The detail response exposes `review.can_investigate`, `approval_reason_required` and `approval_block_reason`. A null block reason indicates current approval eligibility. [Invoice routes](../backend/src/invoice_investigator/api/v1_invoices.py) · [Procurement routes](../backend/src/invoice_investigator/api/procurement.py)

## Validation

A purchase order (PO) supplies business facts to compare with the invoice. The verified supplier comes from its Value Added Tax (VAT) identifier.

A one-line invoice produces 32 check rows before extraction warnings. Each check records a code, message, and `passed`, `failed`, or `skipped` status, with operands and references where available. Any failed check produces a validation exception. A worker failure is a separate technical state.

| Group | Rules |
| --- | --- |
| Completeness | Require invoice number, date, supplier name, currency, three stated totals and at least one item line. Require reference, item, quantity, unit, price, net and VAT rate on every line. Flag ambiguous adjustments and unusable charges as extraction warnings. |
| Supplier and order | Match the supplier by exact VAT identifier. Resolve the claimed PO number and verify that it belongs to the supplier. Compare currency and match line references within the verified PO. Unmatched claims remain visible. |
| Item, unit and price | Compare normalized item words, ignoring case, punctuation, word order and the English articles a, an and the. Normalize recognized piece labels such as `pcs` and `Stk.` to `C62` for validation and cumulative billing. The workbench displays `C62` as `pcs`. Compare other units exactly. Compare unit prices exactly once units and currencies match. |
| Quantity | Require positive quantities. For each comparable line, add valid same-unit quantities from the current invoice and eligible prior invoices, then compare the total against both ordered and received quantities. Prior approved invoices and pending matched invoices in the same session and PO count. Rejected invoices and pending exceptions do not. Skip the cumulative check for a detected duplicate. |
| Duplicates | Look for the same invoice number and verified supplier among other matched or exception invoices in the session. Record the original reference and its status. |
| Financial reconciliation | Compare line net to quantity × price. Sum stated line net amounts and accepted invoice-level charges for invoice net. Compare stated net plus tax with gross. Calculate tax per VAT-rate group. Monetary reconciliation uses two-decimal rounding. Missing charge tax treatment skips tax reconciliation. Flag accepted invoice-level charges even if the arithmetic balances. |

Key checks covers business matching and financial checks. All checks also includes completeness and extraction warnings. Failed is the default when failures exist. Otherwise the screen defaults to Key checks. The table shows `—` for absent values and `N/A` for inapplicable comparisons. [Validator](../backend/src/invoice_investigator/invoices/validation.py) · [UI classification](../frontend/src/features/workbench/Validation.tsx)

## Investigation and guardrails

Investigation requires a pending human decision and a completed validation exception with a failed check other than a duplicate-only finding. The backend first collects direct PO, receipt and same-session billing evidence from the claimed PO reference. Initial email evidence requires a verified supplier and a PO reference. Emails are found by exact PO reference or verified PO association, then expanded by thread within a result limit.

Gemini can request PO searches, receipt lookups, prior invoice searches, and email searches by keyword, thread or date. The backend validates tool arguments and executes bounded, read-only queries. Email lookup always requires the invoice’s verified supplier ID. Prior invoice searches stay in the active session. Email content is untrusted. The last model call produces a structured synthesis. The backend checks that each cited reference was retrieved and that its exact quote occurs in the evidence excerpt. Unsupported findings remain unresolved. The model cannot mutate records, communicate externally, or decide approval. [Investigation agent](../backend/src/invoice_investigator/investigation/v1_agent.py)

## Human review

| Action | Eligibility and result |
| --- | --- |
| Approve a match | Pending approval and a successful current billing check. Records a final approval. |
| Approve an exception | Only unit-price or unexpected-charge failures, a completed investigation, a reason, and a successful current billing check. Any other failed check blocks approval. |
| Reject | Pending approval and a reason. Records a final rejection. |
| Escalate | Pending approval and a reason, including for matched invoices. Records an audit event and leaves approval pending. |

Approval or rejection resolves a completed investigation. If an active investigation finishes after a final decision, its result is saved as resolved. Validation findings remain intact. [Decision policy](../backend/src/invoice_investigator/review/decisions.py)

## Job states and retries

Invoices track validation, investigation, and approval independently. One reusable job row moves through queued, processing, completed, or failed. The worker uses a five-minute lease and four attempts including the initial attempt. Transient errors use backoff with jitter and respect a provider retry deadline when present. Capacity deferral requeues without consuming an attempt. A failed stage can be retried explicitly and resets its attempt counter. A unique claim token prevents a stale worker from writing after lease expiry, retry, or stage change. See the [workflow diagrams](diagrams/workflows.md) and [database states](DATABASE_SCHEMA.md#lifecycle-enums).
