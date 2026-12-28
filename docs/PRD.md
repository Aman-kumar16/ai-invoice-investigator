# AI Invoice Investigator V1 product requirements

This is the maintained V1 product requirements document. The original [v0.2 product baseline](Project-03-PRD-v0.2.docx) remains historical. Git records subsequent edits to this document.

The demo helps a buyer-side Accounts Payable reviewer decide what to do with a supplier invoice. It starts at submission of a predefined private Portable Document Format (PDF) sample and ends with a recorded human decision or escalation. It does not execute payments or modify procurement records.

## V1 requirements

- Inspect shared seeded suppliers, purchase orders (POs), PO lines and goods receipts. Invoice records, documents, prior billing and decisions are private to the submitting demo session.
- Preview a sample without submitting it. On submission, extract invoice claims, match suppliers by exact Value Added Tax (VAT) identifier, and validate against one PO, stable PO line references, applicable receipts and previous billing. Preserve unmatched claims, exact decimals, unexpected charges, and validation findings.
- Ask for an investigation on an eligible exception. The model reads procurement, receipt, prior billing and email evidence through bounded tools. It explains discrepancies, cites evidence, recommends next actions and makes contradictions and gaps visible. An invoice can be investigated once, with technical retries.
- A human approves, rejects, or escalates. Matched invoices may be approved. Price and freight exceptions require a completed investigation and a reason. Other exceptions block approval. Escalation records a reason and keeps the invoice pending. Final decisions are irreversible and auditable.

## Supported scenarios

| Scenario | Expected reviewer outcome |
|---|---|
| [S01](scenarios/S01.md) | Three-way match. Eligible for human approval. |
| [S02](scenarios/S02.md) | Partial delivery and billing. The invoice may match within the received quantity. |
| [S03](scenarios/S03.md) | Sequential invoices against one PO. The second must fit the remaining quantity. |
| [S04](scenarios/S04.md) | Price mismatch. Follow the quotation reference across email threads. Approval requires investigation and justification. |
| [S05](scenarios/S05.md) | Quantity mismatch. Investigation can explain the discrepancy. Approval is blocked. |
| [S06](scenarios/S06.md) | Missing goods receipt. A supplier delivery notice does not establish a receipt. Approval is blocked. |
| [S07](scenarios/S07.md) | Invalid or absent PO. Investigation can suggest candidates. Approval requires valid procurement facts in a future corrective workflow. |
| [S08](scenarios/S08.md) | Duplicate submission. Retain the original reference. Duplicate-only exceptions cannot be investigated or approved. |
| [S09](scenarios/S09.md) | Unexpected freight. Retain the €75 charge. Approval requires investigation and justification. |

## Limits and next increment

V1 supports a single PO per invoice, explicit line references, no currency or unit conversion, and email as the only additional correspondence source. Corrective business updates and revalidation are high-priority V1.1. Continuing an investigation, reversing decisions, external notifications, approval hierarchies, and semantic evidence search are deferred. V1 frontend integration follows backend verification. The [technical specification](SPEC.md) defines interfaces and acceptance criteria.
