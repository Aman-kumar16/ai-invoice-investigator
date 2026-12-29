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

## Scope and limitations

V1 supports a single PO per invoice, explicit line references, exact Value Added Tax (VAT) identifier matching, and seeded email evidence. The demo has no arbitrary uploads, live mailbox connection, procurement edits, payments, currency or unit conversion, or cross-session billing history.

Correction and revalidation, richer supplier identification, additional investigations, reversal, and external notifications are deferred. See the [specification](SPEC.md) for action eligibility and validation rules.
