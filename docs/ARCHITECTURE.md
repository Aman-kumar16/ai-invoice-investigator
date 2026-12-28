# V1 application architecture

This is the maintained V1 architecture. The original [v0.3 architecture baseline](Project-03-Architecture-v0.3.docx) remains historical.

## Web client

The React client routes the invoice register, sample selection, invoice details, and procurement views within one workbench. Record identifiers and browsing filters appear in the URL so reviewers can reopen a view. Request modules consume the Version 1 (V1) application programming interface (API) through the same-origin proxy. Only the server-issued session cookie establishes access to private invoice data.

The client polls active jobs and refreshes persisted state after a successful command. It uses server-provided eligibility to present review actions and displays any conflict returned at commit time. The server verifies invoice document access before returning the Portable Document Format (PDF) bytes. Preview uses a temporary browser URL that is revoked when the selection or dialog closes.

The goods receipt screen resolves order and supplier labels through the existing procurement reads. It requests lines per purchase order because each receipt identifies a purchase order line and the API has no bulk order-line read. This fits the seeded V1 corpus.

## Backend modules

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
