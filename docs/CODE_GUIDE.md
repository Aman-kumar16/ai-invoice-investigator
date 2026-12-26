# Code walkthrough

Start with one invoice. Upload `evals/datasets/development/inputs/over.xml` for a deterministic quantity hold, or use sample A to see an email-backed price investigation. The sample and investigation consume Gemini quota.

## Follow an invoice

Backend paths below start in `backend/src/invoice_investigator/`. Frontend paths start in `frontend/src/`.

| Step | Open first | Follow next |
| --- | --- | --- |
| Open the register | `app/App.tsx` | `pages/InvoiceRegisterPage.tsx` composes upload, list and detail features. |
| Submit or refresh | `features/invoices/useInvoiceRegister.ts` | `lib/api/invoices.ts` uses the shared request client and generated application programming interface (API) types. |
| Resolve the anonymous session | `api/dependencies.py` | The cookie resolves to a session. `invoices/repository.py` scopes both detail reads and locked lookups to it. |
| Queue a document | `api/routes.py` | `invoices/intake.py` enforces size, file signature and session quota. The invoice and job commit together. |
| Extract fields | `worker.py` | `jobs/intake.py` leases work. `extraction/` returns the shared `invoices/schemas.py` representation. |
| Match the order | `invoices/processing.py` | `suppliers.py` identifies the supplier. `matching/service.py` locks the order and reads prior billing. `matching/rules.py` compares prices, receipts and quantities. |
| Check repeated numbers and fees | `matching/duplicates.py` looks for an active invoice in the same session. | `matching/rules.py` checks explicit charges separately from price and quantity. |
| Explain a local hold | `matching/schemas.py` selects the investigation mode used by the worker and browser. | `investigation/local.py` explains the hold without calling a model. |
| Investigate a hold | `jobs/investigation.py` | `investigation/evidence.py` scopes available records. `investigation/agent.py` selects sources and validates citations. `infrastructure/gemini.py` shares provider settings with extraction. |
| Display findings | `api/responses.py` | `features/invoices/InvoiceDetails.tsx` presents matching and investigation independently. |
| Review or escalate | `features/review/ReviewForm.tsx` submits a command. | `review/schemas.py` validates the request. The route locks the session invoice and `review/service.py` checks the transition. |
| Apply a response | `matching/updates.py` constructs a temporary order snapshot. | `matching/service.py` shares billing filters with `investigation/evidence.py`. |
| Link a correction | `review/replacements.py` reserves the link on upload. | `jobs/intake.py` finishes the link or releases it on failure, including a lease timeout. |
| Read history | `db/models.py` maps audit events. | `features/review/AuditHistory.tsx` displays events and matching snapshots. |

## Decisions worth explaining

- The API and worker share one backend package. Their separate entry points let slow model calls run outside web requests and database transactions.
- PostgreSQL already stores pending work. The queue gives the least recently served ready session the next turn and takes its oldest ready job. The claim and turn update commit together. Global arrival order was simpler, but one visitor's batch could delay everyone else.
- The database also tracks the shared Gemini allowance. If the minute limit blocks the first call, the worker can delay the same job. The worker keeps model calls outside the locking transaction.
- An intake job can complete while matching places the invoice on hold. An investigation can then complete without changing that hold. The model has no approval or payment tool.
- Shared relational mappings live in `db/models.py`. Alembic imports those mappings when building migration metadata. The modules share a single transaction where a use case needs it.
- A session limits what a visitor can see. Synthetic order data is shared. Mail is available only through the server-selected sample. Manually uploading the same document does not attach a case.

## Where to test changes

- Parser and model behavior belongs in `backend/tests/unit/`. Provider calls use mocks.
- Database, job and endpoint behavior belongs in `backend/tests/integration/`. The fixture applies migrations to SQLite by default. Set `TEST_DATABASE_URL` only for an isolated PostgreSQL test database.
- Browser components and hooks have colocated tests. `frontend/tests/e2e/` contains the mocked Playwright workflow.
- After an API contract change, regenerate the TypeScript definitions using the command in the root README. Keep generated files free of manual edits.
