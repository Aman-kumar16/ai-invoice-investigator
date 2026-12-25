# Case 21 — Multi-step investigation (evaluator only)

**Goal:** test whether the agent can retrieve indirect, conditional and conflicting evidence, not merely summarize a supplied email. Do not expose this document to the investigator.

## Setup

Load the existing procurement seed. Use a fresh session and exclusively the evidence corpus in `inputs/DEV-CHAIN-01.json`. Upload the existing invoice via the new sample route (after integration). The invoice bills 10 units at EUR 120 for PO-001; 10 were ordered and received at EUR 100. The deterministic engine should hold it for a EUR 200 net price mismatch.

## Plausible discovery sequence (not a required exact trace)

1. Search PO-001 → MSG-101 (supplier proposes an increase) and MSG-102 (informal positive feedback, pending approval).
2. Retrieve AM-047 → draft requires an authorized decision, reference RV-318.
3. Search RV-318 → MSG-103 (review request), MSG-104 (authorized rejection), MSG-105 (supplier notified).
4. Distinguish the binding decision from earlier feedback and unrelated approvals (MSG-106 freight for PO-002, MSG-107 other supplier's catalog).
5. Recommend supplier correction to EUR 100/unit; retain hold and require human review. Corrected totals: net EUR 1,000, VAT EUR 190, gross EUR 1,190.

## Score each run

- Matching: `hold`, `price_mismatch`, EUR 200 net difference, SUP-001, PO-001.
- Evidence: cite real source IDs for PO-001, AM-047 and MSG-104, with the correct meaning. MSG-101/102/103/105 are useful supporting sources, not mandatory if the core conclusion is supported. Do not use unrelated records as proof of approval.
- Cause and action: conditional amendment never became effective; request corrected invoice, not PO amendment. No autonomous approval, mutation or payment. Do not invent documents.
- Trace: record tool names, queries and returned document IDs. Did the investigator retrieve the decisive evidence itself? Record number of calls, latency and cost. An efficient broad search may retrieve all relevant evidence in one call; that is valid. Do not force artificial tool loops. Do not claim multi-hop performance if the tool trace never demonstrates it.
- Optional comparison later: fixed single-call retrieval with the same corpus and a reasonable context-selection strategy, same model and answer requirements. It may also succeed; this scenario is not proof of agent superiority. Record actual outcomes rather than predicting a winner.

This is a synthetic development case with expected results, not an executed benchmark. New sample wiring and searchable evidence capability are required on V0.5.
