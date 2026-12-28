# V1 backend architecture

This is the maintained V1 architecture. The original [v0.3 architecture baseline](Project-03-Architecture-v0.3.docx) remains historical.

| Module | Responsibility |
|---|---|
| `api` | FastAPI contracts, anonymous session scope, request validation, and error mapping. |
| `invoices` | Catalogue, intake, persisted reads, deterministic validation, and shared reservation queries. |
| `procurement` | Read-only queries for shared business records. |
| `jobs/queue.py` | PostgreSQL job claims, retries, stage changes and completion. The V1 worker dispatches by job type. |
| `investigation` | Eligibility, provider orchestration, bounded read-only tools, and citation validation. |
| `review/decisions.py` | Human approval policy, billing recheck, and final decisions with audit events. |
| `db/v1` and `infrastructure` | V1 models, migration and seed contracts, private storage, Gemini request budgeting and provider calls. |

## Investigation

```mermaid
sequenceDiagram
    actor Reviewer
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Worker
    participant Tools as Read-only SQL tools
    participant Gemini
    Reviewer->>API: POST /invoices/{id}/investigate
    API->>DB: Verify eligibility, create investigation, reuse job
    API-->>Reviewer: 202 Accepted
    Worker->>DB: Claim investigation with unique token
    Worker->>Tools: Retrieve direct evidence
    loop Until evidence is sufficient or search budget is spent
        Worker->>Gemini: Evidence and read-only tool declarations
        Gemini-->>Worker: Optional tool calls
        Worker->>Tools: Validate, deduplicate and execute scoped lookup
    end
    Worker->>Gemini: Final synthesis with retrieved evidence
    Gemini-->>Worker: Structured response
    Worker->>DB: Verify citations and persist result for current claim
    Reviewer->>API: GET /invoices/{id}
    API-->>Reviewer: Persisted investigation and job state
```

Tool retrieval uses short read-only transactions. Invoice history queries always take the session from the claimed invoice. Emails are limited to the verified supplier, and excerpts are untrusted data. The worker copies supporting excerpts from actual records and verifies citations before persisting model explanations. Model calls use the shared Gemini quota and occur outside write transactions.

## Human review

```mermaid
sequenceDiagram
    actor Reviewer
    participant API as FastAPI
    participant Review as Human decisions
    participant DB as PostgreSQL
    Reviewer->>API: POST /invoices/{id}/decision
    API->>Review: Authorized invoice, action and reason
    Review->>DB: Lock session and refresh current invoice
    opt Approve
        Review->>DB: Check exception policy and current billing capacity
    end
    Review->>DB: Apply state change and insert audit event
    DB-->>API: Commit
    API-->>Reviewer: Approval status
```

Validation completion and approval both take the same session row lock before computing reservations. Investigation queue transitions also serialize on the job row. Neither the model nor the tool modules can acquire a human decision.
