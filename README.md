# AI Invoice Investigator

A buyer-side demo for German business-to-business invoices. Version 0.6 covers six invoice exceptions, with investigation, human decisions, corrections, revalidation and a session audit history.

## Start here

1. Follow [Run locally](#run-locally), then [try the workflow](#try-the-workflow) with a sample invoice.
2. Read the [code walkthrough](docs/CODE_GUIDE.md) to trace an invoice from the browser through the API, worker, and database.
3. Read the [engineering log](docs/ENGINEERING_LOG.md) for what we chose, what went wrong, and what would make us revisit a decision.
4. Open the [live evaluation results](docs/DEVELOPMENT_RESULTS.md) for measured Gemini outcomes and limitations. The [evaluation strategy](docs/EVALUATION.md) explains how the cases were scored.
5. Use the [deployment walkthrough](docs/DEPLOYMENT.md) to measure capacity and trace a release.

The original scope and design are in the [Product Requirements Document](docs/Project-03-PRD-v0.2.docx) and [architecture baseline](docs/Project-03-Architecture-v0.3.docx). Use the root checkout on `main` for current project documentation. Local Git worktrees under `.tools/` reflect their checked-out branches.

## Run locally

Install Docker Desktop with Linux containers. In the repository root, copy `.env.example` to `.env` only if you do not already have one.

- Set `POSTGRES_PASSWORD` to a new random alphanumeric value before first startup. Keep it unchanged for the existing database volume.
- Set `GEMINI_API_KEY` to enable text PDF extraction, including the sample PDF. Leave it empty for XML-only development.
- Use only synthetic, non-sensitive documents. Plain PDF text goes to Gemini. XML extraction stays local. The investigation notice identifies whether a check stays local or sends selected invoice facts and retrieved evidence to Gemini. Never commit the environment file.

Run `docker compose up --build -d --wait`. Open [the invoice register](http://localhost:5173) or [the API reference](http://localhost:8000/docs). Run `docker compose down` to stop without deleting the database volume. After changing the model or key, run `docker compose up -d worker`.

The worker shares a Gemini budget across sessions and replicas using PostgreSQL. The defaults are 200 requests per UTC day and 12 in any rolling minute. Set `GEMINI_DAILY_REQUEST_LIMIT` and `GEMINI_MINUTE_REQUEST_LIMIT` in the worker environment to adjust them. Each provider attempt, including a retry, counts. A minute limit before the first provider request puts the job back in the queue until a slot is eligible. The worker gives waiting sessions turns and local-only work continues. The daily limit and a limit reached partway through an investigation surface a message. The standalone development evaluator has its own request cap.

## Local release with all development cases

Use a dedicated Compose project for the synthetic records. With the local environment file configured as above, run the following command at the repository root.

```sh
docker compose -p investigator-mvp -f compose.yaml -f compose.demo.yaml up --build -d --wait
```

This builds the static React app, serves it through Nginx, and checks the procurement records after database migrations. The API reads the shared fixture file at startup. Existing records must match it exactly. To review a change to an existing seed row, use a fresh disposable project and database. The historical migrations already supply the original supplier and orders. Keep those identifiers and values compatible.

The [development dataset](evals/datasets/development/README.md) contains the invoices, procurement records and answer files. Use the same Compose files and project name with `stop` to pause the demo. Run the backend tests for the offline replay. See the [evaluation report](docs/DEVELOPMENT_RESULTS.md) for the separately budgeted live run.

## Try the workflow

1. Choose a sample or upload a PDF or XML file up to 5 MiB.
2. Follow the queued, processing and final status in the register.
3. Review the supplier, invoice lines, totals and warnings. An unknown supplier is a review outcome.
4. Both PDF cases should be held for the same EUR 200 price difference against PO-001 and GR-001. The two synthetic cases share invoice INV-DEMO-001 for EUR 1,428.00. Choose **Investigate** on each held invoice to compare the two procurement emails and the recommended next steps. Use separate browser sessions for the two samples. In one session the second submission is also a possible duplicate and uses local checks.

The supported subset covers XRechnung 3.0 invoices in Universal Business Language (UBL) and Cross Industry Invoice (CII) syntax, hybrid ZUGFeRD EN 16931 PDFs with a single invoice XML attachment, and text PDFs. Scans, credit notes and full regulatory conformance validation are outside this increment.

## Upload your own synthetic invoice

Use a readable text PDF, supported invoice XML, or supported hybrid PDF up to 5 MiB. A text PDF needs Gemini for extraction. Use only synthetic data. Scanned PDFs without readable text and password-protected PDFs cannot be processed.

The app looks for the invoice number and date, supplier and buyer, purchase order reference, currency, line items and quantities, prices, charges, and tax and totals. Missing or unclear fields can lead to review. Matching uses the suppliers, approved orders, and receipts already in the demo database. A purchase order number alone is insufficient because the order must belong to the identified supplier. An upload does not create supplier or procurement records.

**Demo scenario.** In a fresh session, upload [the unknown-supplier invoice](evals/datasets/development/inputs/pdf/19-unknown-supplier.pdf). It names an unfamiliar supplier but references the seeded order PO-001. Show the extracted invoice and the supplier warning. Explain that a reviewer can see what was billed, but needs to verify the supplier before matching the order. The same fixture is case 19 in the evaluation dataset.

## Upload your own synthetic invoice

Use a readable text PDF, supported invoice XML, or supported hybrid PDF up to 5 MiB. A text PDF needs Gemini for extraction. Use only synthetic data. Scanned PDFs without readable text and password-protected PDFs cannot be processed.

The app looks for the invoice number and date, supplier and buyer, purchase order reference, currency, line items and quantities, prices, charges, and tax and totals. Missing or unclear fields can lead to review. Matching uses the suppliers, approved orders, and receipts already in the demo database. A purchase order number alone is insufficient because the order must belong to the identified supplier. An upload does not create supplier or procurement records.

**Demo scenario.** In a fresh session, upload [the unknown-supplier invoice](evals/datasets/development/inputs/pdf/19-unknown-supplier.pdf). It names an unfamiliar supplier but references the seeded order PO-001. Show the extracted invoice and the supplier warning. Explain that a reviewer can see what was billed, but needs to verify the supplier before matching the order. The same fixture is case 19 in the evaluation dataset.

## Three-way matching

Upload the synthetic XML files in `evals/datasets/development/inputs/` in a fresh session. These minimal parser examples do not require a model key.

| File | Expected outcome |
| --- | --- |
| partial.xml | Six of ten received units match. Four remain billable. |
| over.xml | Eleven units exceed the available quantity. |
| waiting.xml | Order PO-002 has no receipt. |
| invalid-order.xml | No approved purchase order matches PO-999. |
| charge.xml | A freight fee of 10 euros requires confirmation. |
| partial.xml twice | The second upload is a possible duplicate and exceeds the remaining quantity. |

Use a fresh session per scenario. The seeded orders allow no extra fees. A positive charge on a line or document puts the invoice on hold. Missing or invalid order references also create holds. If the supplier cannot be identified, the order check requires review. Different totals alone do not establish that a fee exists.

Duplicate checks compare the supplier and invoice number across orders in one session, ignoring letter case. The reviewer can open the related document and reject a confirmed repeat. Rejected and superseded invoices no longer block a recheck. Corrections can keep the number of the invoice they replace. No fuzzy matching or external billing history is used.

Matching uses one approved order per invoice and explicit order line references. Other matched invoices in this session reserve quantities until rejected or superseded. Approval keeps the reservation. Price differences, excess quantities and missing receipts put the invoice on hold. Uncertain references require review. Matching never approves payment. Earlier V0.1 records retain their original extraction status until resubmitted.

## Evidence investigation

For a possible duplicate, missing or invalid order, or unexpected charge, the investigator uses local records only. This includes mixed holds. The reviewer must verify any other discrepancies. For price and delivery cases without those flags, the investigator uses Gemini.

From a held invoice, choose **Investigate** and expand the sources when the result appears. Sample A links an agreed increase to an unchanged purchase order. Sample B links a rejected increase to a supplier correction. Manually uploaded invoices never inherit the sample emails, even for an identical PDF. Missing or unreliable evidence should trigger human review.

The browser starts a background investigation with `POST /api/v1/invoices/{id}/investigate`. The invoice register and detail responses include its independent status and findings. One investigation per invoice prevents repeated clicks from spending additional quota. An explicit Gemini HTTP 503 can trigger one extra request per investigation, after a one-second pause. The worker repeats only the failed request. A failed or timed-out run stays visible. To start another investigation, submit a fresh invoice. No recommendation approves an invoice, amends records or sends messages.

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
