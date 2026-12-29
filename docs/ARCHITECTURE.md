# V1 architecture

The browser uses one origin for the workbench and API. PostgreSQL holds the business records and the job queue. The API and worker share a backend image and start as separate processes.

```mermaid
flowchart LR
    Browser -->|"UI and /api"| Web["Vite locally or Nginx release build"]
    Web --> API["FastAPI V1"]
    API --> DB[("PostgreSQL")]
    API --> Storage["Private Supabase Storage"]
    Worker["Python V1 worker"] --> DB
    Worker --> Storage
    Worker --> Gemini["Gemini API"]
```

## Responsibilities and source paths

| Component | Responsibility |
| --- | --- |
| [React pages](../frontend/src/pages) | Sample preview, invoice register, validation, investigation, review, and procurement views. Uses typed V1 requests and polls active jobs. |
| [V1 API](../backend/src/invoice_investigator/v1_main.py) | Routes, cookie-based session access, request validation, and error mapping. Creates jobs and serves authorized PDF bytes. |
| [V1 worker](../backend/src/invoice_investigator/v1_worker.py) and [queue](../backend/src/invoice_investigator/jobs/queue.py) | Claims persisted work, releases the claim transaction before calling providers, and persists the outcome atomically. |
| [Invoice modules](../backend/src/invoice_investigator/invoices) | Catalogue, submission, deterministic validation, and shared billing calculations. |
| [Investigation](../backend/src/invoice_investigator/investigation) | Selects controlled evidence inputs, runs read-only tools, and verifies model citations. |
| [Review](../backend/src/invoice_investigator/review/decisions.py) | Rechecks eligibility, records human actions and reasons, and writes the associated audit event. |

## Design decisions

- **PostgreSQL queue.** One row follows an invoice from extraction to optional investigation. Claims use row locks and a lease token. Work is ordered by availability and invoice creation time. The shared database also reserves Gemini capacity before each call.
- **Short transactions.** Provider calls run outside job write transactions. Validation and approval lock the same session row before checking billing, which keeps concurrent submissions from reserving the same quantity.
- **Separate verification from interpretation.** The validator reconciles claims deterministically. Gemini can follow references and explain discrepancies, while the API owns decisions. Unsupported citations remain unresolved.
- **Session isolation.** The database stores a hash of the anonymous cookie token. The API sets the session scope per transaction for row-level security. The worker needs cross-session job access. The browser receives authorized PDF bytes through the API and previews them with a temporary object URL.
- **Private Storage.** PostgreSQL stores the object key and filename. The backend retrieves the PDF using a server-side key. V1 session expiry blocks access, and cleanup of expired rows and file lifecycle are deferred.

## Environments

```mermaid
flowchart LR
    subgraph Local["Local Docker Compose"]
        LV["Loopback :5173 Vite or Nginx"] --> LA["v1-api on :8000"]
        LP["Loopback :8001 direct API"] --> LA
        LA --> LD[("PostgreSQL 17 volume")]
        LW["v1-worker"] --> LD
    end
    subgraph Target["Production target pending verification"]
        PV["One HTTPS origin for UI and /api"] --> PA["V1 API with session-scoped role"]
        PA --> PD[("Managed PostgreSQL")]
        PW["V1 worker with dedicated role"] --> PD
    end
```

Both environments use private Supabase Storage and server-side Gemini access as shown above.

[Invoice processing, investigation, and review diagrams](diagrams/workflows.md) · [Database relationships](DATABASE_SCHEMA.md) · [Deployment prerequisites](RUNBOOK.md#production-deployment)
