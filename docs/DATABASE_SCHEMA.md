# Database schema — V1 target

Agreed logical schema, not the current deployed database. Existing revision 0008 and its SVG describe the old design; do not treat them as the target. SQL types/defaults beyond the constraints below are implementation details to verify against existing models.

```text
Supplier(id, name, vat_id, address)
PurchaseOrder(id, po_number, supplier_id, currency, issued_date, status)
PurchaseOrderLine(id, purchase_order_id, line_reference, item_name, quantity, unit_price, unit_of_measure)
GoodsReceipt(id, purchase_order_line_id, received_quantity, received_date)
Invoice(id, session_id, invoice_number, po_number, purchase_order_id, supplier_name, supplier_vat_id, supplier_id, invoice_date, due_date, currency, net_amount, tax_amount, gross_amount, validation_status, approval_status, validation_results, file_name, file_path, created_at)
InvoiceLine(id, invoice_id, purchase_order_line_id, po_line_reference, item_name, quantity, unit_of_measure, unit_price, net_amount, vat_rate)
Investigation(id, invoice_id, status, findings, evidence, recommendation, resolution_notes, resolved_at)
AuditEvent(id, invoice_id, event_type, details, created_at)
Email(id, thread_id, supplier_id, purchase_order_id, sender, recipient, subject, body, sent_at)
Session(id, created_at, expires_at, last_served_at)
ProcessingJob(invoice_id, status, attempts, available_at, error)
GeminiUsage(id, day, daily_count, recent_requests)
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
- Invoice `validation_results`, investigation `evidence` and audit `details` are structured data; exact contracts pending. Findings and recommendation preserve AI conclusions separately from source references and human resolution. Resolution fields nullable until resolved.
- Invoice PDF path is an object key in a private Supabase bucket, not a local filesystem path or permanent public URL.
## Lifecycle enums
Use Python string enums and database enum or CHECK constraints for the following allowed values. Do not introduce additional states without agreement.

| Field | Allowed values |
|---|---|
| PurchaseOrder.status | approved (only V1 state) |
| Invoice.validation_status | pending, matched, exception |
| Invoice.approval_status | pending, approved, rejected |
| Investigation.status | pending, completed, resolved |
| ProcessingJob.status | queued, processing, completed, failed |

Retain existing job and usage semantics; audit event types and JSON contracts remain to be defined.

## Seed and reset notes
- Load suppliers, purchase_orders, purchase_order_lines, goods_receipts, emails in that order. Stable internal seed IDs; valid references. Fresh business references are allowed; new PDFs must agree with the new seed.
- Seeding is explicitly triggered and idempotent. Data persists in PostgreSQL; application startup must not seed or reset the database.
- Session activity, invoices, jobs and investigations are created at runtime. Historical billing and multi-upload scenarios require a separate workflow decision; do not seed globally shared user invoices.
- Recreate the development/demo schema from scratch; no legacy migration or backfill required. Reset only through an explicit command against the intended database. Replace scenario-specific evidence retrieval.
- Seed VAT IDs are fictional test-only identifiers (DE000000001–DE000000003), deliberately not official validated VAT numbers. Use exact matching in the demo; never submit them to external validation services.
- Fresh invoice PDFs and scenario catalogue are pending; existing PDFs are not guaranteed compatible.

## Run the V1 database locally

The V1 baseline uses PostgreSQL, `backend/alembic-v1.ini` and the models under `invoice_investigator.db.v1`. The Version 0.6 (V0.6) application still uses `backend/alembic.ini` and requires its own database until the workflow is migrated. The commands below target the local Compose project named `ai-invoice-investigator`.

Run these commands from the repository root with the usual local environment file. On a fresh database, start at the migration command. To **reset** an existing database, stop application services and explicitly drop and recreate only that project's `invoices` database. This permanently deletes its current contents.

```sh
docker compose -p ai-invoice-investigator stop api worker frontend
docker compose -p ai-invoice-investigator up -d --wait db
docker compose -p ai-invoice-investigator exec -T db psql -X -U investigator -d postgres -v ON_ERROR_STOP=1 -c 'DROP DATABASE invoices WITH (FORCE);' -c 'CREATE DATABASE invoices OWNER investigator;'
```

```sh
docker compose -p ai-invoice-investigator run --rm --build db-tools alembic -c alembic-v1.ini upgrade head
docker compose -p ai-invoice-investigator run --rm db-tools python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json
docker compose -p ai-invoice-investigator run --rm db-tools alembic -c alembic-v1.ini check
```

The import inserts missing rows in a single transaction. It accepts a matching dataset on replay and fails if a shared table contains a different or extra row. Run the same import command to verify a second pass reports zero inserts. The migration initializes the Gemini usage counter. Business data enters the database through the import.

### Database integrity and session access

- Python string enums and PostgreSQL check constraints enforce lifecycle values. Composite foreign keys enforce supplier ownership for invoice and email purchase order links. A verified invoice purchase order requires a verified supplier.
- PostgreSQL triggers enforce invoice line ownership in both directions. Set the verified invoice purchase order before attaching verified lines and clear verified lines before changing the order. A purchase order line keeps its original order, including for its receipts.
- PostgreSQL row-level security scopes invoices and their lines, investigations, audit events and processing jobs. Future request transactions must use a restricted database role without `BYPASSRLS` and set `SELECT set_config('invoice_investigator.session_id', :session_id, true)` using the server-authorized session identifier. Shared procurement and emails should have read-only grants for that role. The local migration role has administrator privileges. Request role provisioning, worker access and application wiring belong to the workflow increment.
- To run the database integration tests, set `TEST_DATABASE_URL` to a disposable PostgreSQL instance and run `uv run pytest -q tests/integration/test_v1_database.py` from `backend/`. The suite creates isolated schemas and uses a temporary restricted role to exercise the policies. Use a test role that can create schemas and roles and switch to the test role it creates.

### Local verification

| Command | Result |
|---|---|
| `alembic -c alembic-v1.ini upgrade head` | PostgreSQL 17 applied revision `v1_0001`. |
| `python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json` | First pass inserted 3 suppliers, 13 orders, 14 lines, 16 receipts and 14 emails. The second pass inserted zero rows. |
| `alembic -c alembic-v1.ini check` | No schema changes detected between the migration and the models. |
| `psql` count and join queries | All 16 receipts joined to a line, order and supplier. The seeded database had zero sessions and zero invoices. |
| `pytest -q` against PostgreSQL | All 206 backend tests passed. |
