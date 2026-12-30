# V1 database schema

This describes the implemented PostgreSQL schema. The [SQLAlchemy models](../backend/src/invoice_investigator/db/v1/models.py) and [V1 migrations](../backend/migrations_v1/versions) are authoritative. The current head is `v1_0005`. The legacy migration chain uses a separate database.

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

## Relationships and constraints

Internal IDs are distinct from business references. Every entity uses `id` as its primary key except ProcessingJob, which uses its `invoice_id` foreign key.

- Supplier Value Added Tax (VAT) identifiers are unique when present. Purchase order (PO) numbers are globally unique. A line reference is unique within its PO. Invoice numbers may repeat so duplicate submissions can be recorded.
- Extracted claims and verified invoice links can be null. Composite foreign keys enforce supplier ownership for a verified invoice PO and a known email PO. Triggers enforce that linked invoice lines belong to the verified PO and prevent moving PO lines between orders.
- `thread_id` groups email messages in the emails table. Money and quantities on relational rows use `NUMERIC(23, 8)`. Business dates are date columns and system timestamps are timezone-aware.
- Invoice `additional_charges`: JSONB, NOT NULL, default `[]`; array of objects containing `description` and decimal monetary `amount` (net, in invoice currency). Example: `[{"description":"Shipping","amount":75.00}]`. No separate table.
- Invoice `validation_results` and investigation `evidence` are JSONB arrays. Investigation `findings` and `recommendation` store serialized JSON objects in the existing text columns. Findings include discrepancy, citation references, limitations, contradictions and unresolved questions. Decision audit events store the reason in JSONB `details`. Resolution fields remain nullable until resolved.
- Invoice PDF path is an object key in a private Supabase bucket, not a local filesystem path or permanent public URL.
- Forced row-level security covers invoices, lines, investigations, audit events and jobs. Child policies use the parent invoice's session scope. See the [baseline migration](../backend/migrations_v1/versions/v1_0001_create_v1_database_baseline.py).

## Lifecycle enums
Python string enums and database check constraints define the allowed values.

| Field | Allowed values |
|---|---|
| PurchaseOrder.status | approved (only V1 state) |
| Invoice.validation_status | pending, matched, exception, failed |
| Invoice.approval_status | pending, approved, rejected |
| Investigation.status | pending, completed, failed, resolved |
| ProcessingJob.job_type | invoice_processing, investigation |
| ProcessingJob.status | queued, processing, completed, failed |

The job type defaults to `invoice_processing`. The worker reuses the row for investigation, with `error` storing technical failures and `claim_token` distinguishing active leases. The [specification](SPEC.md#job-states-and-retries) describes transitions and retry behaviour.

Human decisions use `decision_approved`, `decision_rejected` and `decision_escalated` audit events. The decision, resolution fields and event are committed in the same transaction.

The [seed file](../evals/datasets/development/seed/procurement.json) contains stable reference IDs and fictional VAT identifiers. Session records and invoices are created at runtime. See the [runbook](RUNBOOK.md#local-setup) for migration and seed commands.
