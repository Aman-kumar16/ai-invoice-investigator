# Deployment walkthrough

## Measure before choosing a host

Use the release Compose override. It runs the static frontend through Nginx, the FastAPI application programming interface (API), the background worker, and PostgreSQL. Run measurements in a separate Compose project with its own database volume and unused loopback ports. Reuse the root environment file for provider settings. Never include secret values in benchmark output or release notes.

Run this from the repository root in PowerShell. Use another project name if the example name already exists.

```powershell
$env:API_PORT = '18173'
$env:WEB_PORT = '18174'
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
New-Item -ItemType Directory -Force .tools | Out-Null
docker compose -p invoice-capacity run --rm --build db-tools alembic upgrade head
docker compose -p invoice-capacity run --rm db-tools sh -ec 'TEST_DATABASE_URL="$DATABASE_URL" python -m invoice_investigator.db.demo_seed --disposable /legacy-fixtures/procurement-v0.6.json'
docker compose -p invoice-capacity -f compose.yaml -f compose.demo.yaml up --build -d --wait
python scripts/measure_docker.py --project invoice-capacity --api http://127.0.0.1:18174 --output .tools/capacity-xml.json
```

The script samples `docker stats` at idle and while three anonymous sessions each upload ten copies of a synthetic XML invoice and poll for completion. To measure a short live Gemini workload, repeat the command with `--uploads 0 --pdf --investigate --output .tools/capacity-gemini.json`. This uploads one synthetic PDF and starts an investigation in each session. It needs a configured Gemini key and spends provider requests. Run `docker compose -p invoice-capacity -f compose.yaml -f compose.demo.yaml down` with the same environment when finished. This preserves the isolated benchmark volume.

Docker CPU percentages are relative to one logical core. Sampled peaks can miss short spikes. Compare each service to the host plan's limits, then repeat under comparable CPU and memory constraints. Check worker availability and database persistence separately from sizing.

To simulate a small instance, constrain only the benchmark API and worker containers before rerunning:

```powershell
docker update --cpus .10 --memory 512m --memory-swap 512m invoice-capacity-api-1 invoice-capacity-worker-1
```

### Local capacity results

Measured on Docker Desktop with the release Compose override and application commit `7fdace9`. The initial runs went directly to the API. The constrained runs went through Nginx with the API and worker each capped at 0.10 virtual central processing units (vCPU) and 512 MiB. PostgreSQL and Nginx kept their original settings. The live workflow includes PDF extraction and investigation.

| Workload | Completed | Initial run | Constrained run |
| --- | ---: | ---: | ---: |
| 30 XML invoices across 3 sessions | 30/30 on both runs | 4.27 s | 12.32 s |
| 3 text PDFs and investigations across 3 sessions | 3/3 on both runs | 21.04 s | 38.18 s |

| Service | Idle CPU median | Idle memory, sampled max | Load CPU, sampled max before added caps | Load memory, sampled max across runs |
| --- | ---: | ---: | ---: | ---: |
| API | 0.19% | 94 MiB | 144% | 108 MiB |
| Worker | 0.41% | 89 MiB | 23% | 94 MiB |
| PostgreSQL | 0.18% | 64 MiB | 28% | 76 MiB |
| Nginx | 0.00% | 9 MiB | 0% | 11 MiB |

Idle figures use the first run's five samples. The initial runs bypassed Nginx, so its CPU peak on the proxied runs was 0.85%. The largest simultaneous sample across the four containers was about **284 MiB**. It excludes the host operating system and Docker overhead. All jobs finished under the tested per-service limits. The XML burst took almost three times as long in the constrained run. The two live runs also include provider latency, so their difference cannot be attributed to CPU alone. These results support trying small **separate** API and worker instances for a light demo. They do not establish that one 512 MiB host can safely run the whole stack or that a specific free tier supports a persistent database and an always-on worker. Retest on the chosen host.

### Shared backend and restart probe

The benchmark-only Compose override runs the API and worker in one container with a **shared** 0.10 vCPU and 512 MiB limit. PostgreSQL and Nginx remain separate. Use the same loopback ports and generated database password as above, with a different Compose project:

```powershell
docker compose -p invoice-shared-capacity run --rm --build db-tools alembic upgrade head
docker compose -p invoice-shared-capacity run --rm db-tools sh -ec 'TEST_DATABASE_URL="$DATABASE_URL" python -m invoice_investigator.db.demo_seed --disposable /legacy-fixtures/procurement-v0.6.json'
docker compose -p invoice-shared-capacity -f compose.yaml -f compose.demo.yaml -f scripts/compose.capacity.yaml up --build -d --wait --wait-timeout 240
python scripts/measure_docker.py --project invoice-shared-capacity --shared-backend --api http://127.0.0.1:18174 --output .tools/capacity-shared.json
python scripts/check_docker_recovery.py --api http://127.0.0.1:18173 --output .tools/capacity-shared-recovery.json
```

The recovery probe holds a purchase order row briefly so the worker is interrupted after claiming an invoice and before saving its result. It restarts only the shared benchmark backend, keeps the database running, and waits for the original job to complete after its normal lease expires. Use the isolated project because this test intentionally stops the backend. The shared override is for measuring resource contention. It needs proper process supervision before hosting both services in one production container.

The shared backend completed all **30 XML invoices across three sessions in 39.21 seconds**. The slowest invoice took **30.52 seconds** from submission to completion. The backend peaked at **172 MiB** and the three containers together peaked at **257 MiB**, excluding host overhead. The shared backend reached its CPU cap during the burst. The default Docker health check timed out during cold start, so the benchmark override spaces startup probes farther apart.

| HTTP request during the upload workload | Samples | Median | 95th percentile | Slowest |
| --- | ---: | ---: | ---: | ---: |
| Upload submission | 30 | 948 ms | 1,701 ms | 1,897 ms |
| Invoice detail poll | 88 | 899 ms | 1,300 ms | 1,698 ms |

These are client-observed times through Nginx while the worker processes invoices. They include connection and response handling. This test used local XML processing and consumed no Gemini requests.

**Restart result.** The API missed the initial 120-second readiness check and was confirmed available by 165 seconds after the restart. The original XML invoice completed about **301 seconds after restart**, on its second attempt, without another upload or a database change to shorten the lease. The container reported no out-of-memory termination. This verifies recovery for a leased intake job. An in-progress Gemini investigation has its own recovery policy.

**Sizing takeaway.** A combined 512 MiB limit gave this workload memory headroom. The shared 0.10 vCPU limit produced noticeable response latency and a slow restart. Treat it as a tested lower bound for a light local demo. Give the API and worker more CPU headroom or run them separately for a more responsive public demo.

## Render and Supabase deployment

This is a manual deployment after GitHub Actions passes. Keep automatic deploys disabled in Render so a push cannot bypass the CI gate.

### Configure the services

1. Create a Supabase PostgreSQL project in a region close to Render. Copy its session-pooler URI for the long-running backend. Set `DATABASE_URL` in Render to the SQLAlchemy form `postgresql+psycopg://...` and add `sslmode=require`. Keep the database password only in secret fields. The Version 0.6 backend checks its migration revision at startup.
2. Create a Render Docker web service from the repository root, using `backend/Dockerfile`, and set the health-check path to `/health`. The image contains only the sample PDF and its three investigation evidence files. It starts the API and worker together, listens on Render's `PORT`, and exits if either child process exits so Render can restart the service.
3. Set backend environment variables in Render: `DATABASE_URL`, `GEMINI_API_KEY`, `SECURE_COOKIES=true`, `SESSION_COOKIE_SAMESITE=none`, and `CORS_ALLOWED_ORIGINS` to the exact static-site origin (no trailing slash). Set `GEMINI_MODEL`, `GEMINI_DAILY_REQUEST_LIMIT=200`, and `GEMINI_MINUTE_REQUEST_LIMIT=12` if their defaults should be explicit. The Docker image sets `SAMPLE_DIR=/app/samples`.
4. Create a Render static site with root directory `frontend`, build command `npm ci && npm run build`, and publish directory `dist`. Set the public build variable `VITE_API_BASE_URL` to the backend URL with no trailing slash. The browser sends the anonymous session cookie to the API with credentialed requests. In the static site's Headers settings, restore the local security headers: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'self'; connect-src 'self' <backend-origin>; frame-ancestors 'none'; object-src 'none'; base-uri 'self'`.
5. Keep the frontend and API on HTTPS. The generated `onrender.com` service URLs are cross-site, so the API uses `SameSite=None; Secure` plus an exact CORS origin and cross-site POST allowlist. Check cookie behavior in supported browsers; if third-party cookie restrictions interfere, use frontend and API custom domains under the same site, set `SESSION_COOKIE_SAMESITE=lax`, and update the exact origin.

### Release, smoke test and rollback

1. Wait for the backend and frontend continuous integration (CI) jobs to pass. CI runs backend tests against PostgreSQL and builds the backend Docker image. Run `alembic upgrade head` as a separate pre-deployment step with that image and the Version 0.6 database credentials, then manually deploy the same commit to both services.
2. Check the backend `/health` endpoint. In a clean browser session, upload a small synthetic XML invoice and confirm it reaches `completed`. Upload the sample invoice, run an investigation, and confirm the evidence is present. Verify a second browser profile cannot see the first profile's invoices. Check the session cookie is `HttpOnly`, `Secure`, and has the configured `SameSite` value.
3. Check the service logs for startup, migration, worker, and database errors. Confirm no credentials or uploaded document content appear in logs. The app keeps uploads in PostgreSQL and expires anonymous session data after two hours.
4. For recovery, submit a synthetic XML invoice and restart the Render backend from its dashboard while its job is active. Verify the same job completes after the worker lease expires; do not resubmit it. Record the deployment commit, migration revision, and result. This can take several minutes.
5. To roll back, manually deploy the previous known-good Render deployment for both services. Keep the Supabase database and data. Only roll code back when it remains compatible with the applied schema; otherwise deploy a forward fix. The free Supabase tier has no automatic backups, so export data before any migration that could require database recovery.

Render's free web service can sleep after idle periods, and its free plan is intended for testing and previews. When it sleeps, the API and worker sleep together; first requests can have a cold start. Supabase Free can pause an inactive project. This can keep infrastructure cost at zero for a demo, but it does not provide an always-on production service or managed backups. Confirm current provider limits in their dashboards before launch.

| What you see | Where to check |
| --- | --- |
| The build fails | [GitHub Actions workflow](../.github/workflows/intake.yml) and the image build output. |
| The API fails to start or `/health` fails | API and migration logs, then PostgreSQL connectivity and credentials. |
| Uploads fail before a job appears | Frontend proxy and API logs. Check body-size limits and session cookies. |
| An invoice stays queued or processing | Worker status and logs. Check database connectivity, queue state, and Gemini capacity. |
| A release starts failing after rollout | Compare the deployed commit and migration revision with the release record before rolling back. |
