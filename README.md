# AI Invoice Investigator

Version 1 (V1) is an Accounts Payable workbench for reviewing synthetic supplier invoices. It compares an invoice with its purchase order, goods receipts, and prior billing, then helps a reviewer investigate and record a decision.

[Open the live demo](https://ai-invoice-investigator-frontend.onrender.com/#/invoices). After inactivity, the backend can take about a minute to start. If the register fails to load, wait briefly and select **Try again** once. [Open the local demo](http://127.0.0.1:5173) after setup.

## What you can do

1. Preview and submit one of 11 sample Portable Document Format (PDF) files covering nine [scenarios](docs/PRD.md#supported-scenarios).
2. Inspect extracted claims, validation findings, and the supporting procurement records.
3. Investigate an eligible exception. Review cited evidence, recommendations, and limitations.
4. Approve, reject, or escalate and inspect the decision history.

![V1 workbench showing invoice validation](docs/screenshots/v1/03-invoice-details.png)

View the [sample preview](docs/screenshots/v1/02-sample-preview.png), [evidence dialog](docs/screenshots/v1/04-evidence.png), or [mobile view](docs/screenshots/v1/09-mobile.png).

## Architecture and stack

React, TypeScript, and Vite serve the workbench. FastAPI handles session-scoped application programming interface (API) requests. A Python worker processes jobs from PostgreSQL, reads PDFs from private Supabase Storage, and calls Gemini for extraction and investigation. SQLAlchemy and Alembic manage persistence and migrations. Docker Compose runs the local stack. [Architecture](docs/ARCHITECTURE.md)

## Quick start

Start Docker Desktop with Linux containers. Create a local `.env` from `.env.example` if needed, configure the database password and server credentials, and upload the sample PDFs under their catalogue paths. Apply the V1 migrations and seed the reference records before starting the API, worker, and frontend. [Copyable setup commands](docs/RUNBOOK.md#local-setup)

## Documentation

| Document | Purpose |
| --- | --- |
| [Changelog](CHANGELOG.md) | Changes, release history, and significant fixes |
| [Product requirements](docs/PRD.md) | Reviewer workflow, scenarios, scope, and limits |
| [Specification](docs/SPEC.md) | Validation, API, investigation, and review rules |
| [Architecture](docs/ARCHITECTURE.md) | Components, data flow, and decision rationale |
| [Database schema](docs/DATABASE_SCHEMA.md) | Fields, relationships, and constraints |
| [Runbook](docs/RUNBOOK.md) | Setup, testing, troubleshooting, and deployment prerequisites |
