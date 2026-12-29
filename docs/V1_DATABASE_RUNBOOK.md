# V1 local database runbook

The Version 1 (V1) schema uses the Alembic configuration at `backend/alembic-v1.ini`. The Version 0.6 application uses `backend/alembic.ini` and runs in its own Compose project.

## Set up the scenario database

From the repository root, initialize a separate local PostgreSQL database for the current corpus. Set up the local environment file as described in the [project README](../README.md#run-locally).

```sh
docker compose -p investigator-v1-scenarios run --rm --build db-tools alembic -c alembic-v1.ini upgrade head
docker compose -p investigator-v1-scenarios run --rm db-tools python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json
docker compose -p investigator-v1-scenarios run --rm db-tools alembic -c alembic-v1.ini check
```

The import loads 3 suppliers, 10 purchase orders, 11 lines, 11 receipts, and 8 emails. Run the same import command to verify it reports zero inserts on replay. The importer refuses to overwrite a different corpus. Session and invoice records are created by the application workflow.

For an existing disposable local database, explicitly choose its Compose project before resetting it. The commands below target `investigator-v1-scenarios` and permanently delete that project's `invoices` database. Run the setup commands again after the reset.

```sh
docker compose -p investigator-v1-scenarios stop api worker frontend
docker compose -p investigator-v1-scenarios up -d --wait db
docker compose -p investigator-v1-scenarios exec -T db psql -X -U investigator -d postgres -v ON_ERROR_STOP=1 -c 'DROP DATABASE invoices WITH (FORCE);' -c 'CREATE DATABASE invoices OWNER investigator;'
```

## Run the V1 API and invoice worker locally

After migrating and seeding the V1 database, start the V1 application on a local port.

```sh
docker compose -p investigator-v1-scenarios up -d --build v1-api v1-worker frontend
```

Open `http://127.0.0.1:5173` for the frontend or `http://127.0.0.1:8001/docs` for procurement, invoices, investigation and decision routes. Keep the same session cookie across submission, investigation and review. For example, `GET /api/v1/goods-receipts?purchase_order_id=po-010` lists receipts across both lines on that order. Omit the filter for all receipts. Procurement reads create no demo session.

Invoice preview, document access, and processing use the private bucket specified by `INVOICE_STORAGE_BUCKET` at `SUPABASE_URL`. Place the predefined PDFs at the object keys in `evals/datasets/development/sample_catalogue.json`. In Supabase, open **Settings → API Keys** and configure an `sb_secret_…` key as `SUPABASE_SECRET_KEY` in the server environment for the API and worker. The storage client sends it on the `apikey` header. Keep the bucket private and the key out of frontend configuration and source control. [Supabase key migration guide](https://supabase.com/docs/guides/getting-started/migrating-to-new-api-keys)

The secret key takes precedence. Existing setups can use `SUPABASE_SERVICE_ROLE_KEY` while `SUPABASE_SECRET_KEY` is unset or blank. A secret key rejected by Storage surfaces an error without trying the legacy key. After setting the new key, recreate the API and worker containers, preview a sample PDF, and submit it to confirm extraction and validation complete. Once these checks pass, remove the legacy variable from the API and worker environments. Confirm any other project consumers have migrated before deactivating legacy keys in Supabase.

The worker also needs the server-side `GEMINI_API_KEY`. The model and request caps are configurable through `GEMINI_MODEL`, `GEMINI_DAILY_REQUEST_LIMIT`, and `GEMINI_MINUTE_REQUEST_LIMIT`.

The local Compose project uses a disposable database owner connection. For hosted use, run the API and worker with distinct database credentials. Give the API a role subject to row-level security. The worker must be able to claim jobs across sessions and needs a dedicated role with `BYPASSRLS` and grants limited to the workflow tables it uses. Keep worker database credentials out of the API environment.

V1 uses a five-minute lease and four attempts including the initial attempt. A transient failure waits five seconds times two for each successive retry, plus up to three seconds of jitter, or until a later provider retry deadline. Configured Gemini capacity deferral consumes no attempt.

Set `GEMINI_INVESTIGATION_MAX_CALLS` to an integer from 1 to 3, with 3 as the default. The last call synthesizes findings. A technical retry or quota deferral restarts that investigation's retrieval, and the shared request budget still counts every Gemini request already made. No manual continuation is available.

To follow Gemini request failures, run `docker compose -p investigator-v1-scenarios logs --tail 100 -f v1-worker`. Replace the project name if you used a different one. The worker logs the HTTP status and identifies schema complexity rejections. Prompts, invoice evidence, and credentials are excluded from these messages.

## Run database checks

Set `TEST_DATABASE_URL` to a disposable PostgreSQL instance and run `uv run pytest -q tests/integration/test_v1_database.py` from `backend/`. The suite creates isolated schemas and temporary roles. The test database role must be able to create schemas and roles and switch to the temporary roles it creates.

To verify V1 with controlled external responses, run `uv run pytest -q tests/integration/test_v1_review.py tests/integration/test_v1_invoices.py tests/integration/test_procurement.py tests/integration/test_v1_database.py tests/unit/test_v1_scenario_dataset.py` against the same PostgreSQL test instance.

Use a role without `BYPASSRLS` for the V1 application and give it read-only grants for shared records. Each request transaction will set the authorized session using `SELECT set_config('invoice_investigator.session_id', :session_id, true)`. Set the verified purchase order before attaching verified invoice lines, and clear verified line links before changing an order link.

The packaged migration and seed ran against a temporary PostgreSQL 17 schema. The seed replay inserted zero rows, and Alembic reported no schema drift. The PostgreSQL backend suite passed all 227 tests, including the static checks for all eleven invoices.
