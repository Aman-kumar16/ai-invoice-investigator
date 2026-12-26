# Deployment walkthrough

## Measure before choosing a host

Use the release Compose override. It runs the static frontend through Nginx, the FastAPI application programming interface (API), the background worker, and PostgreSQL. Run measurements in a separate Compose project with its own database volume and unused loopback ports. Reuse the root environment file for provider settings. Never include secret values in benchmark output or release notes.

Run this from the repository root in PowerShell. Use another project name if the example name already exists.

```powershell
$env:API_PORT = '18173'
$env:WEB_PORT = '18174'
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
New-Item -ItemType Directory -Force .tools | Out-Null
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

## First staging release

1. Provision PostgreSQL and set the database connection for the API and worker. Set the Gemini key only for the worker. Use HTTPS and secure cookies at the staging site.
2. Deploy the same tested commit for the API and worker. Apply the Alembic migrations before starting the worker, then seed the staging database with the synthetic procurement records.
3. Check `/health`, upload a matching invoice, try the [unknown-supplier example](../README.md#upload-your-own-synthetic-invoice), and check isolation in two browser profiles.
4. Record the commit, service configuration names, migration revision, and smoke-test results. Once this works manually, automate the same steps in the release workflow and retain the prior tested release for rollback. Review migration compatibility before rolling back code against a newer database.

| What you see | Where to check |
| --- | --- |
| The build fails | [GitHub Actions workflow](../.github/workflows/intake.yml) and the image build output. |
| The API fails to start or `/health` fails | API and migration logs, then PostgreSQL connectivity and credentials. |
| Uploads fail before a job appears | Frontend proxy and API logs. Check body-size limits and session cookies. |
| An invoice stays queued or processing | Worker status and logs. Check database connectivity, queue state, and Gemini capacity. |
| A release starts failing after rollout | Compare the deployed commit and migration revision with the release record before rolling back. |
