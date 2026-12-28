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

## Run database checks

Set `TEST_DATABASE_URL` to a disposable PostgreSQL instance and run `uv run pytest -q tests/integration/test_v1_database.py` from `backend/`. The suite creates isolated schemas and temporary roles. The test database role must be able to create schemas and roles and switch to the temporary roles it creates.

Use a role without `BYPASSRLS` for the V1 application and give it read-only grants for shared records. Each request transaction will set the authorized session using `SELECT set_config('invoice_investigator.session_id', :session_id, true)`. Set the verified purchase order before attaching verified invoice lines, and clear verified line links before changing an order link.

The packaged migration and seed ran against a temporary PostgreSQL 17 schema. The seed replay inserted zero rows, and Alembic reported no schema drift. The PostgreSQL backend suite passed all 227 tests, including the static checks for all eleven invoices.
