# V1 workflows

## Intake and three-way matching

```mermaid
flowchart TD
    Preview["Preview sample"] --> PDF["API streams private PDF"]
    Submit["Submit sample"] --> Queue["Create invoice and queued job"]
    Queue --> Extract["Worker reads PDF and extracts claims with Gemini"]
    Extract --> Identify["Verify supplier VAT ID, PO and line references"]
    Identify --> Match["Compare lines, ordered and received quantities, and prior billing"]
    Match --> Totals["Reconcile totals, charges and duplicates"]
    Totals --> Save["Persist claims and checks and mark matched or exception"]
    Extract -->|"Technical failure"| Retry["Queue retry or mark failed"]
```

## Investigation

```mermaid
sequenceDiagram
    actor Reviewer
    participant API as FastAPI
    participant Worker
    participant DB as PostgreSQL
    participant Gemini
    Reviewer->>API: Investigate an eligible exception
    API->>DB: Queue investigation
    Worker->>DB: Claim job and load initial scoped evidence
    loop Optional tool calls within the request budget
        Worker->>Gemini: Ask what evidence is missing
        Gemini-->>Worker: Request read-only tool
        Worker->>DB: Validate and execute scoped lookup
        DB-->>Worker: Evidence excerpts
    end
    Worker->>Gemini: Request structured synthesis
    Gemini-->>Worker: Findings and citations
    Worker->>Worker: Validate response and exact quotes
    Worker->>DB: Save result and complete job
    Reviewer->>API: Read persisted findings and sources
```

## Human review

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Pending: Escalate with reason and record event
    Pending --> Approved: Approve after eligibility and billing checks
    Pending --> Rejected: Reject with reason
    Approved --> [*]
    Rejected --> [*]
```

Validation and investigation are separate from approval. See the [specification](../SPEC.md) for action eligibility and retries.
