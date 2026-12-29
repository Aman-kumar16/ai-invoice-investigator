# Database schema — V1 target

Agreed logical schema, not the current deployed database. Existing revision 0008 and its SVG describe the old design; do not treat them as the target. SQL types/defaults beyond the constraints below are implementation details to verify against existing models.

```text
Supplier(id, name, vat_id, address)
PurchaseOrder(id, po_number, supplier_id, currency, issued_date, status)
PurchaseOrderLine(id, purchase_order_id, line_reference, item_name, quantity, unit_price, unit_of_measure)
GoodsReceipt(id, purchase_order_line_id, received_quantity, received_date)
Invoice(id, session_id, invoice_number, po_number, purchase_order_id, supplier_name, supplier_vat_id, supplier_id, invoice_date, due_date, currency, net_amount, tax_amount, gross_amount, additional_charges, validation_status, approval_status, validation_results, file_name, file_path, created_at)
InvoiceLine(id, invoice_id, purchase_order_line_id, po_line_reference, item_name, quantity, unit_of_measure, unit_price, net_amount, vat_rate)
Investigation(id, invoice_id, status, findings, evidence, recommendation, resolution_notes, resolved_at)
AuditEvent(id, invoice_id, event_type, details, created_at)
Email(id, thread_id, supplier_id, purchase_order_id, sender, recipient, subject, body, sent_at)
Session(id, created_at, expires_at, last_served_at)
ProcessingJob(invoice_id, job_type, status, attempts, available_at, error, claim_token)
GeminiUsage(id, day, daily_count, recent_requests)
```

## Entity relationship diagram

The diagram uses physical table names and shows keys and selected business fields. Keep its cardinalities and keys in sync with the schema when adding a migration.

```mermaid
erDiagram
    suppliers ||..o{ purchase_orders : supplies
    purchase_orders ||..o{ purchase_order_lines : contains
    purchase_order_lines ||..o{ goods_receipts : receives
    sessions ||..o{ invoices : owns
    suppliers |o..o{ invoices : "verified supplier"
    purchase_orders |o..o{ invoices : "verified order"
    invoices ||..o{ invoice_lines : contains
    purchase_order_lines |o..o{ invoice_lines : "verified order line"
    invoices ||..o| investigations : "has investigation"
    invoices ||..o{ audit_events : records
    invoices ||--o| processing_jobs : "has processing job"
    suppliers ||..o{ emails : "has correspondence"
    purchase_orders |o..o{ emails : "known order"

    suppliers {
        string id PK
        string vat_id UK
    }
    purchase_orders {
        string id PK
        string supplier_id FK
        string po_number UK
    }
    purchase_order_lines {
        string id PK
        string purchase_order_id FK
        string line_reference
    }
    goods_receipts {
        string id PK
        string purchase_order_line_id FK
    }
    sessions {
        string id PK
    }
    invoices {
        string id PK
        string session_id FK
        string supplier_id FK
        string purchase_order_id FK
        string invoice_number
        enum validation_status
        enum approval_status
        jsonb additional_charges
    }
    invoice_lines {
        string id PK
        string invoice_id FK
        string purchase_order_line_id FK
        string po_line_reference
    }
    investigations {
        string id PK
        string invoice_id FK, UK
        enum status
    }
    audit_events {
        integer id PK
        string invoice_id FK
    }
    processing_jobs {
        string invoice_id PK, FK
        enum job_type
        enum status
        string claim_token "nullable"
    }
    emails {
        string id PK
        string supplier_id FK
        string purchase_order_id FK
        string thread_id
    }
    gemini_usage {
        integer id PK
    }
```

## Relationships and keys
All `id` attributes are primary keys; ProcessingJob instead uses `invoice_id` as its primary key and FK. Internal IDs are distinct from business references. Physical tables use snake_case plural names, retaining existing `gemini_usage`.

| Parent | Child | Child foreign key | Children per parent |
|---|---|---|---|
| Supplier | PurchaseOrder | supplier_id | 0..N |
| PurchaseOrder | PurchaseOrderLine | purchase_order_id | 0..N |
| PurchaseOrderLine | GoodsReceipt | purchase_order_line_id | 0..N |
| Session | Invoice | session_id | 0..N |
| Supplier | Invoice | supplier_id (nullable) | 0..N |
| PurchaseOrder | Invoice | purchase_order_id (nullable) | 0..N |
| Invoice | InvoiceLine | invoice_id | 0..N |
| PurchaseOrderLine | InvoiceLine | purchase_order_line_id (nullable) | 0..N |
| Invoice | Investigation | invoice_id (unique) | 0..1 |
| Invoice | AuditEvent | invoice_id | 0..N |
| Invoice | ProcessingJob | invoice_id (PK) | 0..1 |
| Supplier | Email | supplier_id | 0..N |
| PurchaseOrder | Email | purchase_order_id (nullable) | 0..N |

- Supplier VAT ID unique when present; PO number globally unique; PO line `(purchase_order_id, line_reference)` unique. Do not impose uniqueness on invoice number; duplicates must be recordable and detected in the applicable session/supplier context.
- Required parent links are non-null except those explicitly marked nullable. Invoice extracted claims can be null before extraction or when absent; verified links stay null until established. Ensure matched PO belongs to matched supplier and matched PO line belongs to matched PO. Known email PO must belong to its supplier.
- `thread_id` groups email messages; no separate thread entity. `sent_at` is a timestamp. Preserve decimal precision for monetary amounts and quantities; never use floating point for money. Business dates are dates, system timestamps UTC.
- Invoice `additional_charges`: JSONB, NOT NULL, default `[]`; array of objects containing `description` and decimal monetary `amount` (net, in invoice currency). Example: `[{"description":"Shipping","amount":75.00}]`. No separate table.
- Invoice `validation_results` and investigation `evidence` are JSONB arrays. Investigation `findings` and `recommendation` store serialized JSON objects in the existing text columns. Findings include discrepancy, citation references, limitations, contradictions and unresolved questions. Decision audit events store the reason in JSONB `details`. Resolution fields remain nullable until resolved.
- Invoice PDF path is an object key in a private Supabase bucket, not a local filesystem path or permanent public URL.
## Lifecycle enums
Use Python string enums and database enum or CHECK constraints for the following allowed values. Do not introduce additional states without agreement.

| Field | Allowed values |
|---|---|
| PurchaseOrder.status | approved (only V1 state) |
| Invoice.validation_status | pending, matched, exception, failed |
| Invoice.approval_status | pending, approved, rejected |
| Investigation.status | pending, completed, failed, resolved |
| ProcessingJob.job_type | invoice_processing, investigation |
| ProcessingJob.status | queued, processing, completed, failed |

The job type is required and defaults to `invoice_processing` for extraction and validation. When an investigation is requested, the workflow reuses the same row for `investigation`, which performs AI evidence retrieval and investigation.

When technical retries are exhausted, the workflow marks the job and its associated phase as `failed`. For `invoice_processing` this is `Invoice.validation_status`. For `investigation` it is `Investigation.status`. Technical error details are stored exclusively in `ProcessingJob.error`. Manual retry resets the failed phase to pending, requeues the job and resets its retry counter. Revision `v1_0005` adds a nullable claim token to distinguish each worker lease, including across stage changes and retry-counter resets. Investigation and review use the existing schema.

Human decisions use `decision_approved`, `decision_rejected` and `decision_escalated` audit events. The decision, resolution fields and event are committed in the same transaction.

## Seed and reset notes
- Load suppliers, purchase_orders, purchase_order_lines, goods_receipts, emails in that order. Stable internal seed IDs; valid references. Fresh business references are allowed; new PDFs must agree with the new seed.
- Seeding is explicitly triggered and idempotent. Data persists in PostgreSQL; application startup must not seed or reset the database.
- Session activity, invoices, jobs and investigations are created at runtime. Multi-upload scenarios use sequential submissions in the same session; do not seed globally shared user invoices.
- Recreate the development/demo schema from scratch; no legacy migration or backfill required. Reset only through an explicit command against the intended database. Replace scenario-specific evidence retrieval.
- Seed VAT IDs are fictional test-only identifiers (DE000000001–DE000000003), deliberately not official validated VAT numbers. Use exact matching in the demo; never submit them to external validation services.
- Fresh invoice PDFs and sample catalogue are supplied. Legacy PDFs are not compatible by assumption.

See the [V1 database runbook](V1_DATABASE_RUNBOOK.md) for local setup, seed replacement, and verification.
