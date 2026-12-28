# Project owner guide

This is the short route to understanding the product before reading the code.

## Read in this order

| Order | File | What it answers | Keep in mind |
| --- | --- | --- | --- |
| 1 | [Product requirements](Project-03-PRD-v0.2.docx) | What problem and MVP scope we agreed on. | This is the original product intent. Check the README for what is implemented now. |
| 2 | [README](../README.md) | What a visitor can do, supported files, and local run instructions. | This is the current user-facing behavior and its boundaries. |
| 3 | [Architecture](Project-03-Architecture-v0.3.docx) | How the browser, API, worker, Gemini and PostgreSQL fit together. | Read it as the design baseline; the code walkthrough shows the actual paths. |
| 4 | [Version 0.6 dataset guide](../evals/legacy-v0.6/README.md) | What each fixture and answer file is for. | The app gets inputs only. Expected answers stay in the evaluator. |
| 5 | [Development results](DEVELOPMENT_RESULTS.md) | What happened on the known synthetic cases. | This is not an accuracy claim for unseen supplier invoices. |
| 6 | [Engineering log](ENGINEERING_LOG.md) | Why we made the main tradeoffs and what remains limited. | Revisit the stated conditions before changing a settled rule. |
| 7 | [Deployment guide](DEPLOYMENT.md) | How the Render and Supabase demo is configured and checked. | The free services can sleep or pause; a restart recovery check is still manual. |
| 8 | [Code walkthrough](CODE_GUIDE.md) | Where one invoice travels through frontend, API, worker and database. | Use this when you are ready to study implementation or file a code change. |

## What “sample” and “upload” mean

Both start an invoice job. A **sample** asks the server to use one of its checked-in synthetic PDFs and tags the invoice with a known case ID. That tag lets the investigator retrieve the case's synthetic email evidence. A **file upload** sends the visitor's chosen PDF or XML to the same intake flow without a case ID. It cannot inherit sample emails, create a supplier, create a purchase order, or send anything to an accounting system.

After intake, the API stores the document and a queued job in PostgreSQL. The worker extracts invoice fields, identifies a supplier from the seeded demo records, and compares the invoice with its purchase order and receipts. XML parsing and matching are local. A readable text PDF uses Gemini for extraction. Price or delivery investigations can use Gemini too; straightforward duplicate, invalid-order and charge checks use local rules. The investigator advises and cites evidence. A person still makes the review decision. Anonymous session data expires after two hours.

Use synthetic files only. The development fixtures are deliberately small and known. They test behavior; they are not a representative sample of real supplier invoices.

## What the useful examples test

| Example | What you are checking | Gemini? |
| --- | --- | --- |
| `partial.xml` | Local XML extraction and received-quantity matching: six received units match and four remain. | No |
| `over.xml` | An invoice quantity above what was ordered or received is held. | No |
| `waiting.xml` | The order has no receipt, so the invoice is held. | No |
| `invalid-order.xml` | A PO reference that does not match an approved order is held for review. | No |
| `charge.xml` | An extra freight charge is surfaced for a reviewer. | No |
| `partial.xml` twice in one session | Duplicate detection and quantity reservation within a session. | No |
| Built-in Sample A and B | The same PDF has a €200 price difference; contrasting synthetic emails should lead to different recommendations. A needs a formal procurement update; B needs a corrected supplier invoice. | Yes: extraction and investigation |
| `DEV-CHAIN-01` / case 21 | The investigator follows a multi-message price-amendment thread, finds the authorized rejection and cites its evidence. | Yes |
| `19-unknown-supplier.pdf` | A PO number does not make an unfamiliar supplier match. The app extracts what it can, warns the reviewer and does not enroll the supplier. | Yes: extraction |

The XML files directly under `inputs/` are convenient manual examples, separate from the 23 scored development scenarios. The PDF samples reuse a document with different evidence files so you can see how the evidence changes advice while the invoice discrepancy stays the same.

## The database at a glance

The demo has two kinds of records:

- **Reference data:** suppliers, purchase orders, order lines and goods receipts. Migrations seed the small synthetic baseline used for matching.
- **Visitor work:** anonymous sessions, uploaded invoices and their lines, processing jobs, investigations and audit events. The original file bytes are stored with the invoice so session cleanup can remove them together. A separate Gemini-usage table holds the shared request budget.

The invoice links to a known supplier only when identification succeeds. A purchase order must belong to that supplier, and receipt quantities are compared with the order line and earlier matched invoices in that same session. This is a demo database, not a connection to a buyer's ERP or a real supplier master.

## What our tests do and do not prove

- Backend unit tests check parsing, matching rules, provider boundaries and failure handling.
- Backend integration tests exercise database migrations, endpoints and worker jobs. GitHub Actions runs them against PostgreSQL.
- Frontend tests check components and browser flows; the automated browser scenarios mock API responses.
- The evaluator compares extraction, matching, citations and recommendations on the checked-in synthetic cases. The latest report records 23 scenarios, 27 upload steps and 55 provider requests across the evaluation and follow-ups. These cases were visible during development, so the score does not predict unseen-document accuracy.
- On 27 December 2026, the live demo passed smoke checks for health, cross-origin session cookies, XML processing, sample PDF extraction and Gemini investigation. Restarting the live backend while a job is active has not been checked yet.

## Which repository version to read

As of 27 December 2026, use `main` for current code. `release/v0.6` and tag `v0.6.0-alpha.1` point to the same commit as `main` (`8872099`). The public Render URLs responded during smoke testing, but their public responses do not reveal the exact deployed Git ref; Render's deployment details are authoritative.

## Turning a demo surprise into a useful issue

In a GitHub issue, record the browser, whether you used a built-in sample or your own synthetic file, the session setup, exact steps, expected result and actual result. Include the invoice status and a redacted screenshot if helpful. Never attach a real supplier invoice, API key, session cookie or unredacted service log.
