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
| Hosted register fails to load after inactivity | Each request times out after 30 seconds. Render's free backend can take about a minute to start. The initial register read retries once after three seconds on timeout or HTTP 502, 503, or 504. If it still fails, use **Try again**. For persistent errors, capture the Network status and timing, then check backend health, Render logs, and the frontend rewrite. [Render startup behavior](https://render.com/docs/free#spinning-down-on-idle) |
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

Reuse the existing Render Static Site and free Docker Web Service, and the existing Supabase project. Use synthetic data only. Keep automatic deploys off for both services and select **Manual Deploy → Deploy a specific commit** after the database and settings are ready. GitHub Actions uses disposable databases only. The V1 launcher checks the migration head before it starts the API and worker. Cutover, migration, seeding, and deployment each require an explicit operator action. Render's free web service can sleep while idle, which also pauses its worker. [Render manual deployments](https://render.com/docs/deploys)

### Tag and promote a release

`main` contains tested changes. The permanent `production` branch points to the approved release candidate. Use semantic version tags for each release, starting with `v1.0.0`.

From the repository root in PowerShell 7, replace the placeholder with the exact commit whose `main` checks passed. Create and push its annotated tag:

```powershell
git fetch origin main
if ($LASTEXITCODE) { throw 'Could not fetch main' }
$releaseCommit = '<tested-main-commit-sha>'
$version = 'v1.0.0'
git merge-base --is-ancestor $releaseCommit origin/main &&
    git tag -a $version $releaseCommit -m "Release $version" &&
    git push origin "refs/tags/$version"
if ($LASTEXITCODE) { throw 'Tagging or publishing the release tag failed' }
```

After release approval, promote the published tag. The first promotion creates `production`. Later promotions must fast-forward.

```powershell
$version = 'v1.0.0'
git fetch origin "refs/tags/${version}:refs/tags/${version}"
if ($LASTEXITCODE) { throw 'Could not fetch the release tag' }
$approvedCommit = git rev-parse --verify "refs/tags/$version^{commit}"
if ($LASTEXITCODE) { throw 'Could not resolve the release commit' }
git push origin "${approvedCommit}:refs/heads/production"
if ($LASTEXITCODE) { throw 'Production promotion failed' }
```

For the first V1 release, turn off Auto-Deploy before changing either existing Render service from `release/v0.6` to `production`. Deploy the promoted commit manually on both services after the approved database steps below. Render deployment history records which commit actually went live.

### Render settings

| Setting | Existing frontend Static Site | Existing backend Docker Web Service |
| --- | --- | --- |
| Repository and branch | This repository, `production` | This repository, `production` |
| Root directory | `frontend` | Repository root |
| Build and publish | `npm ci && npm run build`, publish `dist`, Node.js 24 (`NODE_VERSION=24`) | Dockerfile `./backend/Dockerfile`, build context `.` |
| Docker Command | — | `python -m invoice_investigator.serve --v1` |
| Health check | — | `/health`, on Render's `PORT` |
| Auto-Deploy | Off | Off |

On the existing static site, add a **Rewrite** from `/api/*` to `https://<existing-backend-host>/api/*` above any catch-all rule. Use the existing backend's public HTTPS hostname. The browser continues to call `/api/v1` on the frontend origin, and the cookie is scoped to that origin. The V1 frontend uses no API base URL or credentials in its build environment. The Compose Nginx configuration is for local release testing. [Render external rewrite example](https://render.com/articles/how-to-proxy-analytics-through-your-own-domain)

For static-site paths, configure the frontend security headers. Use `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'self'; frame-src blob:; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`. Ensure any existing rule preserves PDF preview and that proxied API responses retain `Cache-Control: no-store`.

| Backend environment variable | Value |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL for `invoice_v1_api`. The API role is subject to Row Level Security (RLS). |
| `WORKER_DATABASE_URL` | Separate SQLAlchemy PostgreSQL URL for `invoice_v1_worker`. The launcher passes it as the worker's `DATABASE_URL`. |
| `SECURE_COOKIES` | `true`. V1 issues a host-only `Secure; HttpOnly; SameSite=Lax` cookie with a two-hour lifetime. |
| `SESSION_COOKIE` | `invoice_v1_session` to keep V1 separate from legacy cookies. |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `INVOICE_STORAGE_BUCKET` | Existing project HTTPS URL, backend-only secret key, and existing private bucket name. |
| `GEMINI_API_KEY` | Worker credential. |
| `GEMINI_MODEL`, `GEMINI_INVESTIGATION_MAX_CALLS`, `GEMINI_MINUTE_REQUEST_LIMIT`, `GEMINI_DAILY_REQUEST_LIMIT` | Optional. Defaults are `gemini-3.5-flash-lite`, `3`, `12`, and `200`, respectively. |

Use the Supabase **Session pooler** host on port 5432, copied from the target project's Connect dialog. Use `postgresql+psycopg://<role>.<project-ref>:<encoded-password>@<pooler-host>:5432/postgres?sslmode=require&connect_timeout=5`. Percent-encode reserved characters in passwords. Keep the migration credential outside Render and all secrets out of the frontend. The legacy `VITE_API_BASE_URL`, `CORS_ALLOWED_ORIGINS`, and `SESSION_COOKIE_SAMESITE` settings are unused by V1. [Supabase connection strings](https://supabase.com/docs/guides/database/connecting-to-postgres)

### Approved V0.6 cutover and backup

Run this section only after destructive-operation approval. Stop legacy writes before the final backup and keep both deployments manual. Use a PostgreSQL client compatible with the target server. These examples use PowerShell 7 from the repository root. Set the target project details from its Connect dialog and let the client prompt for the password.

```powershell
$env:PGHOST = '<session-pooler-host>'
$env:PGPORT = '5432'
$env:PGDATABASE = 'postgres'
$env:PGUSER = 'postgres.<project-ref>'
$env:PGSSLMODE = 'require'
psql -X -W -v ON_ERROR_STOP=1 -c '\conninfo' -c 'SELECT version_num FROM public.alembic_version;'

$legacyTables = @('alembic_version', 'audit_events', 'gemini_usage', 'goods_receipts',
  'investigations', 'invoice_lines', 'invoices', 'processing_jobs',
  'purchase_order_lines', 'purchase_orders', 'sessions', 'suppliers')
New-Item -ItemType Directory -Force archive | Out-Null
$backup = "archive/v06-cutover-$(Get-Date -Format yyyyMMdd-HHmmss).dump"
$tableArgs = $legacyTables | ForEach-Object { "--table=public.$_" }
pg_dump -W --format=custom --strict-names --file=$backup @tableArgs
if ($LASTEXITCODE) { throw 'V0.6 backup failed' }
pg_restore --list $backup
if ($LASTEXITCODE) { throw 'V0.6 archive is unreadable' }
```

Confirm the project, require legacy revision `0008`, review the archive contents, and rehearse restoring the archive to a separate disposable database before cutting over. Open `psql -X -W -v ON_ERROR_STOP=1` and run the following in the confirmed Supabase session. The table list comes from the legacy migrations. The single transaction uses `RESTRICT` so an external dependency aborts the cutover. Preserve Storage, Auth, other schemas, and unrelated public objects. If the check or drop fails, investigate and keep the original objects.

```sql
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $guard$
BEGIN
    IF (SELECT array_agg(version_num ORDER BY version_num) FROM public.alembic_version)
        IS DISTINCT FROM ARRAY['0008']::varchar[] THEN
        RAISE EXCEPTION 'Expected the V0.6 Alembic head 0008';
    END IF;
END
$guard$;
DROP TABLE public.alembic_version, public.audit_events, public.gemini_usage,
    public.goods_receipts, public.investigations, public.invoice_lines, public.invoices,
    public.processing_jobs, public.purchase_order_lines, public.purchase_orders,
    public.sessions, public.suppliers RESTRICT;
COMMIT;
```

### Manual V1 migration, grants and seeding

Build the backend from the reviewed checkout. Use the administrator's SQLAlchemy URL for just the following Docker commands. Set its schema search path to `public` with the variable shown below. Confirm the PostgreSQL target before running the migration.

```powershell
docker build -f backend/Dockerfile -t invoice-v1-cutover:local .
if ($LASTEXITCODE) { throw 'Backend build failed' }
$env:DATABASE_URL = Read-Host 'Supabase administrator SQLAlchemy URL' -MaskInput
$env:PGOPTIONS = '-c search_path=public'
try {
    docker run --rm -e DATABASE_URL -e PGOPTIONS invoice-v1-cutover:local alembic -c alembic-v1.ini upgrade head
    if ($LASTEXITCODE) { throw 'V1 migration failed' }
    docker run --rm -e DATABASE_URL -e PGOPTIONS invoice-v1-cutover:local alembic -c alembic-v1.ini current --check-heads
    if ($LASTEXITCODE) { throw 'V1 migration head not verified' }
} finally {
    Remove-Item Env:DATABASE_URL, Env:PGOPTIONS
}
```

Before seeding or starting either service, connect as the administrator with `psql -X -W -v ON_ERROR_STOP=1`. Run the following once for new dedicated roles. Review any existing role with either name before proceeding. Revoke Data API access to the named V1 application tables only. The Storage client retains its existing access to the private bucket. [Supabase database roles](https://supabase.com/docs/guides/database/postgres/roles) · [Supabase Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)

```sql
BEGIN;
CREATE ROLE invoice_v1_api LOGIN NOBYPASSRLS;
CREATE ROLE invoice_v1_worker LOGIN BYPASSRLS;

REVOKE ALL ON TABLE public.alembic_version, public.audit_events, public.emails,
    public.gemini_usage, public.goods_receipts, public.investigations, public.invoice_lines,
    public.invoices, public.processing_jobs, public.purchase_order_lines,
    public.purchase_orders, public.sessions, public.suppliers
    FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON SEQUENCE public.audit_events_id_seq
    FROM PUBLIC, anon, authenticated, service_role;

GRANT USAGE ON SCHEMA public TO invoice_v1_api, invoice_v1_worker;
GRANT USAGE ON SEQUENCE public.audit_events_id_seq TO invoice_v1_api, invoice_v1_worker;
GRANT SELECT ON public.alembic_version TO invoice_v1_api;
GRANT SELECT ON public.suppliers, public.purchase_orders, public.purchase_order_lines,
    public.goods_receipts, public.sessions, public.invoices, public.invoice_lines,
    public.processing_jobs, public.investigations, public.audit_events
    TO invoice_v1_api, invoice_v1_worker;

GRANT INSERT, UPDATE ON public.sessions, public.invoices, public.processing_jobs,
    public.investigations TO invoice_v1_api;
GRANT INSERT ON public.audit_events TO invoice_v1_api;

GRANT SELECT ON public.emails, public.gemini_usage TO invoice_v1_worker;
GRANT UPDATE ON public.sessions, public.gemini_usage TO invoice_v1_worker;
GRANT INSERT, UPDATE ON public.invoices, public.processing_jobs, public.investigations
    TO invoice_v1_worker;
GRANT INSERT ON public.invoice_lines, public.audit_events TO invoice_v1_worker;
COMMIT;
```

Set strong passwords interactively in the same `psql` session with `\password invoice_v1_api` and `\password invoice_v1_worker`. Verify `rolbypassrls` is false for the API and true for the worker using `SELECT rolname, rolbypassrls FROM pg_roles WHERE rolname IN ('invoice_v1_api', 'invoice_v1_worker');`. Verify no access is inherited from project-specific grants. From each login via the same pooler, check `SELECT current_user, current_schema();`. The API should read `alembic_version` and should see zero unscoped invoice rows. For the worker, verify `BEGIN; SET LOCAL row_security = off; SELECT invoice_id FROM public.processing_jobs LIMIT 0; ROLLBACK;` succeeds. Test row isolation with populated data during the post-deploy smoke check.

Seed only the intended synthetic V1 demo database. The seed checks for conflicts and does not replace existing rows.

```powershell
$env:DATABASE_URL = Read-Host 'Supabase administrator SQLAlchemy URL' -MaskInput
$env:PGOPTIONS = '-c search_path=public'
$fixture = (Resolve-Path evals/datasets/development/seed/procurement.json).Path
try {
    docker run --rm -e DATABASE_URL -e PGOPTIONS --mount "type=bind,source=$fixture,target=/fixtures/procurement.json,readonly" invoice-v1-cutover:local python -m invoice_investigator.db.v1.seed --disposable /fixtures/procurement.json
    if ($LASTEXITCODE) { throw 'V1 demo seeding failed' }
} finally {
    Remove-Item Env:DATABASE_URL, Env:PGOPTIONS
}
```

In the existing private bucket, verify the catalogue's `samples/` object paths. Upload only missing V1 fixture PDFs. Leave existing buckets, policies, and unrelated objects in place.

### Approved manual deploy and smoke checks

1. Disable automatic deploys before changing the linked branch or environment. After approval, manually deploy the reviewed commit to the backend first. Verify `GET https://<backend-host>/health` returns `200` with `{"status":"ok"}`. A database error returns `503`. The URL checks connectivity and session-table access. The supervisor exits if either child stops, and the worker checks its queue privileges at startup.
2. Deploy the same commit to the existing Static Site. Verify `GET https://<frontend-host>/api/v1/invoice-samples` returns catalogue JSON without a redirect. In browser developer tools, verify the frontend origin serves `/api/v1/invoices` with `Cache-Control: no-store`. Check the first response sets `Secure`, `HttpOnly`, and `SameSite=Lax` without `Domain`, and that subsequent requests send the cookie through the rewrite.
3. Use a fresh browser session to preview a PDF, submit S01, and confirm the worker marks it matched. Use a separate browser profile to confirm its register is empty and the first invoice's detail returns `404`. Submit S04 and verify live Gemini investigation and cited evidence. Check retry and worker restart recovery where scheduled. Verify acceptable access and abuse controls before sharing the public URL.
4. Confirm both services show the same deployed commit in Render deployment history. Record the release tag, V1 migration revision, and smoke results. For an application-only rollback, use a previously verified V1 build with a compatible schema. V0.6 cannot run on the V1 schema. Restoring V0.6 requires a separately approved database rollback from the legacy backup. Keep the archive and restore rehearsal available.

The actual Render settings, Supabase logins and grants, HTTPS rewrite and cookie round trip, live provider calls, and cutover remain subject to verification on the existing services after approval.
