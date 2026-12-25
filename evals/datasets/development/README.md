# Synthetic development dataset

Edit the following files here. The application sees only the inputs directory.

| File | Purpose |
| --- | --- |
| seed/procurement.json | Shared suppliers, purchase orders, lines and receipts. Amounts are decimal strings. |
| inputs/pdf and inputs/invoice.pdf | Text invoices. The shared invoice has two linked email scenarios and a plain upload scenario. |
| inputs/DEV-PRICE-*.json | Email evidence and references to existing orders. |
| inputs/format-smoke | Structured invoice parser checks. |
| expected/normalized.json | Expected extraction by filename. |
| expected/cases.json | Expected steps, holds, evidence and actions. Each scenario starts a fresh session. |

The five small XML fixtures directly under inputs support existing regression tests and manual demos. They are separate from the scored cases. The original archive is a backup. Its SQL, run sheet and duplicated procurement details are redundant.

For a new scenario, add the source invoice, record its normalized fields once and reference the input in the case steps. Keep related uploads in the same case for billing history. Use the same filename for reused inputs. Add procurement records only when the scenario needs them. Use a fresh disposable database when changing existing records. Keep future unseen evaluation cases separate from this development suite.

Dataset v2 adds case 21. Choose **Trace a price amendment** in the sample picker. The investigator searches the case documents by reference or keyword and can fetch results by ID. The evaluation records queries, returned IDs and citations. Use the optional --compare-single switch only when running the comparison baseline.
