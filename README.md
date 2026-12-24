# AI Invoice Investigator

A buyer-side demo for German business-to-business invoices. Version 0.4 adds human decisions, escalation, corrected invoices, revalidation and an audit history to the matching and investigation workflow.

## Run locally

Install Docker Desktop with Linux containers. In the repository root, copy `.env.example` to `.env` only if you do not already have one.

- Set `POSTGRES_PASSWORD` to a new random alphanumeric value before first startup. Keep it unchanged for the existing database volume.
- Set `GEMINI_API_KEY` to enable text PDF extraction, including the sample PDF. Leave it empty for XML-only development.
- Use only synthetic, non-sensitive documents. Plain PDF text goes to Gemini. XML extraction stays local. Starting an investigation sends selected invoice facts and retrieved evidence to Gemini. Never commit the environment file.

Run `docker compose up --build -d --wait`. Open [the invoice register](http://localhost:5173) or [the API reference](http://localhost:8000/docs). Run `docker compose down` to stop without deleting the database volume. After changing the model or key, run `docker compose up -d worker`.

## Try the workflow

1. Choose a sample or upload a PDF or XML file up to 5 MiB.
2. Follow the queued, processing and final status in the register.
3. Review the supplier, invoice lines, totals and warnings. An unknown supplier is a review outcome.
4. Both PDF cases should be held for the same EUR 200 price difference against PO-001 and GR-001. The two synthetic cases share invoice INV-DEMO-001 for EUR 1,428.00. Choose **Investigate** on each held invoice to compare the two procurement emails and the recommended next steps. For independent runs use separate browser sessions.

The supported subset covers XRechnung 3.0 invoices in Universal Business Language (UBL) and Cross Industry Invoice (CII) syntax, hybrid ZUGFeRD EN 16931 PDFs with a single invoice XML attachment, and text PDFs. Scans, credit notes and full regulatory conformance validation are outside this increment.

## Three-way matching

Upload the synthetic XML files in `evals/datasets/development/inputs/` in a fresh session. These minimal parser examples do not require a model key.

| File | Expected outcome |
| --- | --- |
| partial.xml | Six of ten received units match. Four remain billable. |
| over.xml | Eleven units exceed the available quantity. |
| waiting.xml | Order PO-002 has no receipt. |

Matching uses one approved order per invoice and explicit order line references. Other matched invoices in this session reserve quantities until rejected or superseded. Approval keeps the reservation. Price differences, excess quantities and missing receipts put the invoice on hold. Uncertain references require review. Matching never approves payment. Earlier V0.1 records retain their original extraction status until resubmitted.

## Evidence investigation

From a held invoice, choose **Investigate** and expand the sources when the result appears. Sample A links an agreed increase to an unchanged purchase order. Sample B links a rejected increase to a supplier correction. Manually uploaded invoices never inherit the sample emails, even for an identical PDF. Missing or unreliable evidence should trigger human review.

The browser starts a background investigation with `POST /api/v1/invoices/{id}/investigate`. The invoice register and detail responses include its independent status and findings. One investigation per invoice prevents repeated clicks from spending additional quota. A failed or timed-out run stays visible. To try again, submit a fresh invoice. No recommendation approves an invoice, amends records or sends messages.

## Human review

The register shows the latest outcome. Reviewers can add notes, record an escalation with a reason and responsible party, reject with a reason, or approve a match. Approval and rejection are final simulated decisions. Escalations send no messages. An investigation remains advisory and a successful recheck still needs a separate approval.

For a missing receipt on PO-002, Receiving can supply a simulated receipt. For the agreed price in sample A, Procurement can supply a simulated purchase order amendment. These predefined responses apply to the selected invoice only. They leave the shared orders and receipts unchanged. Revalidation uses the current quantity reservations and retains any outstanding discrepancies.

A reviewer can link a corrected upload to an unresolved invoice. The reviewer is responsible for selecting the correct document. Successful extraction supersedes the original even if the correction has its own hold. Failed processing leaves the original open. The audit history covers events recorded since the migration and expires with the anonymous session.

## Development

See the [code walkthrough](docs/CODE_GUIDE.md) to trace an invoice from upload through matching and evidence review.

- `backend/` contains FastAPI, SQLAlchemy, migrations, extraction and a database-backed worker. With Python 3.13 and uv, run `uv sync --locked`, `uv run pytest -q`, `uv run ruff check` and `uv run ruff format --check` there.
- `frontend/` contains React, TypeScript, Vite and Tailwind. With Node 24, run `npm ci`, `npm run dev`, `npm test`, `npm run lint`, `npm run format:check` and `npm run build` there. Regenerate types with `npm run api:types` against the local API after contract changes. Use `npx playwright install chromium` then `npm run test:e2e` for browser tests.
- `evals/datasets/development/` contains the synthetic development inputs and separate expected outcomes. Only the inputs directory is mounted in the application.
- `docs/` contains the Word product and architecture baselines, [evaluation strategy](docs/EVALUATION.md) and [engineering log](docs/ENGINEERING_LOG.md).

## Local demo boundaries

The browser stores an anonymous session cookie. Access expires after two hours from session creation. The running worker periodically removes expired sessions and their invoices, documents, lines and jobs. If it is stopped, cleanup resumes when it restarts. This does not control provider retention or copies in database backups.

Compose binds to localhost. Do not expose the development server publicly. Public deployment still requires transport security, secure cookies, global request and model budgets, abuse controls, retention verification and a production frontend server.
