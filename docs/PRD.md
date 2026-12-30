# V1 product requirements

V1 helps buyer-side Accounts Payable reviewers decide what to do with a supplier invoice. Start with a predefined synthetic Portable Document Format (PDF) sample. Finish with a recorded decision or escalation.

## Workflow

1. Browse shared suppliers, purchase orders (POs), order lines and goods receipts.
2. Preview and submit a sample. Inspect extracted claims and their comparison with procurement records and prior billing in the same session.
3. Investigate an eligible exception. Review cited excerpts, recommendations, and uncertainty.
4. Approve, reject, or escalate. An escalation records a reason and leaves the invoice pending. Final decisions are irreversible within V1.
5. Reopen the invoice to see saved results and audit history. Session records and documents are private to the submitting browser.

## Supported scenarios

| Scenario and sample ID | Expected behaviour |
| --- | --- |
| S01 · `s01` | PO-001 matches ten ordered, received, and invoiced units. Eligible for human approval. |
| S02 · `s02` | PO-002 has 100 ordered and 60 received. Billing 60 can pass. |
| S03 · `s03-a`, `s03-b` | Approve the 60-unit invoice first, then submit the 40-unit invoice in the same session. Together they fit PO-003. |
| S04 · `s04` | PO-004 lists EUR 800 per unit and the invoice claims EUR 850. Quotation `Q-784` leads to a separate email thread. Approval requires completed investigation and a reason. |
| S05 · `s05` | PO-005 has 100 ordered and received units against 120 billed. Approval is blocked. |
| S06 · `s06` | PO-006 has no recorded receipt. A supplier's delivery claim is evidence to review. Approval is blocked. |
| S07 · `s07`, `s07-missing` | The invoice claims an unknown PO or omits it. Investigation can suggest candidates. Approval is blocked. |
| S08 · `s08` | Submit the same PDF twice in one session. The duplicate links to the original and cannot be approved. A duplicate-only exception is ineligible for investigation. |
| S09 · `s09` | Retain and reconcile an unexpected EUR 75 freight charge. Approval requires completed investigation and a reason. |

The [catalogue](../evals/datasets/development/sample_catalogue.json) supplies display metadata and Storage paths. The [expected outcomes](../evals/datasets/development/expected/cases.json) are test fixtures.

## Scenario walkthroughs

Each walkthrough records the fixture, sequence, and acceptance criteria. The diagrams use logical roles. See the [workflow diagrams](diagrams/workflows.md) for the current application flow.

### S01 — Successful three-way matching

**Business situation**

PO-001: 10 docking stations ordered, received and invoiced at EUR 100.

PDF fixtures: DT-2026-101.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Matched; expandable validation checks
    User->>App: Approve or reject
    App->>DB: Record decision
```

**Acceptance criteria**

Matched; show expandable checks. Human approval required. No investigation.

### S02 — Partial delivery and partial billing

**Business situation**

PO-002: 100 bearings ordered, 60 received and invoiced at EUR 20.

PDF fixtures: DI-2026-102.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Matched; expandable validation checks
    User->>App: Approve or reject
    App->>DB: Record decision
```

**Acceptance criteria**

Matched; 40 outstanding. No investigation.

### S03 — Multiple invoices against one PO

**Business situation**

PO-003: 100 bearings received (60 + 40). Submit 60-unit invoice, approve, then submit 40-unit invoice.

PDF fixtures: DI-2026-103.pdf, DI-2026-104.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: First invoice matched
    User->>App: Approve first invoice
    App->>DB: Record approval
    User->>App: Submit second invoice
    App->>Extractor: Extract second invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Check cumulative billing
    App-->>User: Second invoice matched
```

**Acceptance criteria**

Both match in the same session. Cumulative billed quantity is 100; no global historical invoices.

### S04 — Price mismatch

**Business situation**

PO-004: 20 laptops ordered and received at EUR 800; billed at EUR 850.

PDF fixtures: DT-2026-105.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Exception with validation details
    User->>App: Click Investigate
    App->>Agent: Start investigation
    loop Evidence needed
        Agent->>DB: Search authorized business records and emails via tools
        DB-->>Agent: Evidence
    end
    Agent-->>App: Findings, citations, recommendation
    App-->>User: Present evidence and uncertainty
```

**Acceptance criteria**

EUR 1,000 price exception. Follow Q-784 from MSG-401 to unlinked thread T-784; MSG-403 authorizes increase. Exclude PO-010 correspondence. Recommend verify authority and correct PO; no automatic clearance.

### S05 — Quantity mismatch

**Business situation**

PO-005: 100 brackets ordered and received; billed for 120 at EUR 20.

PDF fixtures: DI-2026-106.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Exception with validation details
    User->>App: Click Investigate
    App->>Agent: Start investigation
    loop Evidence needed
        Agent->>DB: Search authorized business records and emails via tools
        DB-->>Agent: Evidence
    end
    Agent-->>App: Findings, citations, recommendation
    App-->>User: Present evidence and uncertainty
```

**Acceptance criteria**

20 excess units / EUR 400. No authorization in corpus; recommend corrected invoice, explicitly state evidence not found.

### S06 — Missing goods receipt

**Business situation**

PO-006: 50 filters ordered, no goods receipt; billed for 50 at EUR 40.

PDF fixtures: DI-2026-107.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Exception with validation details
    User->>App: Click Investigate
    App->>Agent: Start investigation
    loop Evidence needed
        Agent->>DB: Search authorized business records and emails via tools
        DB-->>Agent: Evidence
    end
    Agent-->>App: Findings, citations, recommendation
    App-->>User: Present evidence and uncertainty
```

**Acceptance criteria**

Missing receipt. MSG-601 claims delivery; recommend warehouse verification and recording receipt outside current app. Email is not a receipt.

### S07 — Invalid or missing purchase order

**Business situation**

Invoice for 30 chairs at EUR 50 references PO-999 or omits PO. Actual candidate PO-007.

PDF fixtures: DB-2026-108.pdf, DB-2026-109.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Exception with validation details
    User->>App: Click Investigate
    App->>Agent: Start investigation
    loop Evidence needed
        Agent->>DB: Search authorized business records and emails via tools
        DB-->>Agent: Evidence
    end
    Agent-->>App: Findings, citations, recommendation
    App-->>User: Present evidence and uncertainty
```

**Acceptance criteria**

Invalid/missing PO exception; search supplier/item/amount and MSG-701. Suggest candidate only; supplier must clarify. No automatic PO reassignment.

### S08 — Duplicate invoice

**Business situation**

PO-008: 20 paper cartons ordered/received/billed at EUR 25. Submit same PDF twice in same session.

PDF fixtures: DB-2026-110.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: First invoice matched
    User->>App: Submit same PDF again
    App->>Extractor: Extract duplicate
    Extractor-->>App: Structured invoice data
    App->>DB: Find original invoice in session
    App-->>User: Duplicate; original link and status; approval blocked
```

**Acceptance criteria**

First submission matched; second exact duplicate exception with original link and status. Prevent duplicate approval; no investigation for duplicate-only exception.

### S09 — Unexpected charges

**Business situation**

PO-009: ten docking stations at EUR 100 plus EUR 75 freight.

PDF fixtures: DT-2026-111.pdf

**Sequence**

```mermaid
sequenceDiagram
    actor User
    participant App as Application
    participant Extractor as AI Extractor
    participant DB as PostgreSQL
    participant Agent as AI Investigator
    User->>App: Select and submit sample PDF
    App->>Extractor: Extract invoice
    Extractor-->>App: Structured invoice data
    App->>DB: Read business records and session billing
    DB-->>App: Records
    App->>App: Deterministic validation
    App-->>User: Exception with validation details
    User->>App: Click Investigate
    App->>Agent: Start investigation
    loop Evidence needed
        Agent->>DB: Search authorized business records and emails via tools
        DB-->>Agent: Evidence
    end
    Agent-->>App: Findings, citations, recommendation
    App-->>User: Present evidence and uncertainty
```

**Acceptance criteria**

Unexpected charge; MSG-901/902 document agreed freight. Human verifies; no automatic clearance. Charge must survive extraction and be included in total checks.

## Scope and limitations

V1 supports a single PO per invoice, explicit line references, exact Value Added Tax (VAT) identifier matching, and seeded email evidence. The demo has no arbitrary uploads, live mailbox connection, procurement edits, payments, currency or unit conversion, or cross-session billing history.

Correction and revalidation, richer supplier identification, additional investigations, reversal, and external notifications are deferred. See the [specification](SPEC.md) for action eligibility and validation rules.
