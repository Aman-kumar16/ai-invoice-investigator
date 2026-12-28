# AI Invoice Investigator

A buyer-side Accounts Payable demo for German business-to-business invoices. Version 1 (V1) supports nine synthetic scenarios across 11 sample Portable Document Format (PDF) files. Reviewers submit a sample, compare it with procurement records, investigate eligible discrepancies, and record a human decision.

## Run locally

Install Docker Desktop with Linux containers. In the repository root, copy `.env.example` to `.env` if you do not already have one.

- Set `POSTGRES_PASSWORD` to a random alphanumeric value for the local V1 database. Keep it unchanged for that database volume.
- Set the server-side Supabase Storage configuration and Gemini key. See the [database and storage runbook](docs/V1_DATABASE_RUNBOOK.md#run-the-v1-api-and-invoice-worker-locally).
- Keep credentials in the local environment and use the provided synthetic samples.

```sh
docker compose -p investigator-v1-scenarios run --rm --build db-tools alembic -c alembic-v1.ini upgrade head
docker compose -p investigator-v1-scenarios run --rm db-tools python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json
docker compose -p investigator-v1-scenarios up --build -d --wait v1-api v1-worker frontend
```

Open the [invoice register](http://127.0.0.1:5173) or the [application programming interface (API) reference](http://127.0.0.1:8001/docs). Stop the services with `docker compose -p investigator-v1-scenarios down` to retain the database volume.

## Review a sample invoice

1. Select a sample, open its PDF preview, and submit it. Submission queues extraction and deterministic validation.
2. Compare invoice claims with expected values. Check the original invoice for a duplicate and prior billing for a quantity discrepancy.
3. For an eligible exception, start an artificial intelligence (AI) investigation. Inspect cited excerpts, limitations, contradictions, and unresolved questions.
4. Approve an eligible invoice, reject it, or record an escalation. Rejection, escalation, and approval of an exception require a reason. Escalation leaves the invoice pending. Final decisions and processing events appear in the invoice audit history.
5. Use Purchase Orders, Goods Receipts, and Suppliers to inspect the shared records.

For sequential invoices, submit and approve the first sample in the same browser session before submitting the second. For the duplicate scenario, submit the same sample twice in one session. Invoice records, documents, and audit history are scoped to the anonymous browser session. Its cookie expires after two hours.

## Development

- [Product requirements](docs/PRD.md), [technical specification](docs/SPEC.md) and [architecture](docs/ARCHITECTURE.md) describe V1.
- [Scenario catalogue and fixtures](evals/README.md) identify the samples, procurement records, and expected results.
- [Frontend development](frontend/README.md) covers build checks, browser testing, and screenshots.
- [Database runbook](docs/V1_DATABASE_RUNBOOK.md) covers migrations, worker configuration, and PostgreSQL regression checks.
- [Version 0.6 release](https://github.com/Aman-kumar16/ai-invoice-investigator/tree/release/v0.6) contains the earlier upload and correction workflow. Its database uses a separate migration history.
