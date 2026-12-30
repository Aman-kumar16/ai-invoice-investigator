# V1 runbook

## Local setup

Start Docker Desktop with Linux containers. Work from the repository root. Create `.env` from `.env.example` if it does not exist.

| Setting | Use |
| --- | --- |
| `POSTGRES_PASSWORD` | Set a random alphanumeric local password. Keep the same value for an existing database volume. |
| `SUPABASE_URL`, `INVOICE_STORAGE_BUCKET` | Set the HTTPS project URL and private bucket name. Upload the [PDF fixtures](../evals/datasets/development/inputs/pdf) at the paths in the [catalogue](../evals/datasets/development/sample_catalogue.json), for example `samples/DT-2026-101.pdf`. |
| `SUPABASE_SECRET_KEY` | Set the Supabase `sb_secret_…` key for the server API and worker. The legacy `SUPABASE_SERVICE_ROLE_KEY` is a fallback when the new setting is blank. The secret key takes precedence. |
| `GEMINI_API_KEY` | Set the worker credential for extraction and investigation. |
| `GEMINI_MODEL`, `GEMINI_MINUTE_REQUEST_LIMIT`, `GEMINI_DAILY_REQUEST_LIMIT` | Defaults are `gemini-3.5-flash-lite`, 12 requests per rolling minute, and 200 per UTC day. |
| `GEMINI_INVESTIGATION_MAX_CALLS` | One to three per attempt, default three. The last call synthesizes findings. |
| `WEB_PORT`, `V1_API_PORT`, `SESSION_COOKIE` | Optional overrides. Defaults are 5173, 8001 and `invoice_session`. |

Keep Storage and Gemini secrets out of frontend settings and Git. For a key migration, test preview and invoice processing with the new key before retiring the legacy credential. [Supabase key migration guide](https://supabase.com/docs/guides/getting-started/migrating-to-new-api-keys)

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Set the values above in .env before running the following commands.
docker compose -p investigator-v1-scenarios run --rm --build db-tools alembic -c alembic-v1.ini upgrade head
docker compose -p investigator-v1-scenarios run --rm db-tools python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json
docker compose -p investigator-v1-scenarios up --build -d --wait v1-api v1-worker frontend
```

Open the [workbench](http://127.0.0.1:5173) or [API reference](http://127.0.0.1:8001/docs). Use the same Compose project name throughout. Explicit service names select V1. The legacy `api` and `worker` services use a separate migration history and are run against a separate database.

The V1 API has no Compose health probe. The frontend proxy may briefly return 502 while the API starts even after `up --wait` returns. Check that the direct API reference responds before troubleshooting a persistent proxy error.

The V1 seed loads 3 suppliers, 10 orders, 11 order lines, 11 receipts, and 8 emails. It can be rerun and reports zero inserts when the corpus already matches. Startup checks the migration head without applying migrations or seeding. To inspect drift and stop the stack while retaining the volume:

```powershell
docker compose -p investigator-v1-scenarios run --rm db-tools alembic -c alembic-v1.ini check
docker compose -p investigator-v1-scenarios down
```

For frontend iteration outside Compose, use Node.js 24 and run `npm ci` followed by `npm run dev` in `frontend/`. Stop the Compose frontend first when both use port 5173. Vite proxies `/api` to port 8001 by default. Override with `API_TARGET`. Run `npm run api:types` with the V1 API on port 8001 when changing its contract.

## Testing

From `backend/` with Python 3.13 and `uv`, run:

```powershell
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run mypy src
$env:TEST_DATABASE_URL = 'postgresql+psycopg://postgres:<test-password>@127.0.0.1:5432/postgres'
uv run pytest -q
```

Point `TEST_DATABASE_URL` only at a disposable PostgreSQL instance. The V1 tests create isolated schemas and temporary roles. The test role needs permission to create those schemas and roles and switch to the roles it creates.

From `frontend/`, run:

```powershell
npm ci
npm run format:check
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

For the seeded browser suite, run `uv run python -m tests.integration.browser_v1` from `backend/` with the test database URL set. In a separate PowerShell terminal in `frontend/`, run:

```powershell
$env:V1_BROWSER_CHECK = '1'
$env:API_TARGET = 'http://127.0.0.1:8017'
npm run test:e2e
```

The seeded suite exercises the real API, queue, PostgreSQL and decision policy with local PDFs and controlled Gemini responses. Install Chromium or set `BROWSER_CHANNEL=msedge` if Edge is installed. Optionally set `V1_SCREENSHOT_DIR` to a local capture directory. These tests establish behaviour on the fixture set. Check live Storage and Gemini separately before release.

The [repository checks workflow](../.github/workflows/intake.yml) runs on pushes, pull requests, and manual dispatch. It covers backend lint, formatting, types, PostgreSQL integration tests, the seeded V1 browser suite, and legacy container startup. Frontend checks cover formatting, lint, unit tests, the production build, and browser tests with mocked responses. The workflow audits locked Python runtime dependencies and checks the Node dependency tree for high and critical advisories.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| API unavailable or migration startup fails | Use `docker compose -p investigator-v1-scenarios ps` and API logs. Confirm the V1 migration head and database project. |
| Catalogue loads but PDF preview fails | Confirm the private bucket name, exact object path, and server-side Storage key. |
| Invoice stays queued | Check worker startup, database access, Gemini limits, and job status. Deferred work is available at its next scheduled time. |
| Gemini rejects an investigation | Use the worker logs below. HTTP 400 marked `schema too complex` refers to the structured response schema. [Recorded incident and fix](../CHANGELOG.md#unreleased-v1) |
| Another session gets 404 | Check which browser profile submitted the invoice and whether its two-hour cookie expired. |

```powershell
docker compose -p investigator-v1-scenarios logs --tail 100 v1-api
docker compose -p investigator-v1-scenarios logs --tail 100 -f v1-worker
```

Gemini rejection logs include the HTTP status and a safe category. When reporting an issue, include the scenario ID, steps, and redacted relevant output.

## Production deployment

**V1 deployment is pending approval and verification.** Continuous integration builds the backend and the Nginx release frontend, applies V1 migrations to disposable PostgreSQL, and checks container startup and same-origin application programming interface (API) routing. The workflow builds and runs images only on the runner. The historical Render setup used a separate static site and legacy backend. The V1 browser expects a same-origin `/api`.

V1 uses anonymous sessions and shared procurement reads. Use synthetic data for this workbench. Verify abuse controls at the deployment edge before allowing public access to routes that read Storage or enqueue provider work.

After release approval, verify these steps in a staging environment:

1. Select the reviewed Git commit. Establish an HTTPS frontend origin and route `/api/` to the V1 API. The Nginx release configuration assumes a service named `v1-api` on port 8000. Adapt and verify upstream routing for the chosen host.
2. Provision managed PostgreSQL and private Storage. Prepare a migration credential, an API role subject to row-level security, and a dedicated worker role with `BYPASSRLS` and only the grants required by the worker. Validate role grants and database connectivity independently.
3. Back up the target database. Apply `alembic -c alembic-v1.ini upgrade head` and explicitly seed the intended V1 database if it is the synthetic demo. Upload the catalogue PDFs separately. Do not apply V1 migrations to the older release database.
4. Configure server-only credentials. Start the V1 API via `uvicorn invoice_investigator.v1_main:app` with the host and port required by the platform. Start the worker via `python -m invoice_investigator.v1_worker`. Use `SECURE_COOKIES=true` on the V1 API behind HTTPS. The backend image’s default command starts the legacy combined service, so override it for each V1 service.
5. Verify the release proxy, worker startup, cookie and session isolation, PDF preview, validation, investigation, retry and decision workflows with synthetic records. Check recovery after a worker restart. Confirm the platform health probe uses a route supported by V1, such as a staged probe of `/api/v1/invoice-samples`. The legacy `/health` path is not a V1 contract.
6. Record the deployed commit and migration revision after an approved rollout. Roll back to a known compatible application build or apply a forward fix when the schema has changed. Verify the backup and restore plan before migrating production.

Host selection and configuration, V1 health probes, production credentials and grants, live provider smoke tests, deployment automation, and rollback remain unverified.
