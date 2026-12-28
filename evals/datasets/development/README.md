# Synthetic MVP evaluation dataset

This directory is the canonical test dataset for the local MVP. It contains the 23 scenarios and 27 upload steps from the consolidated v2 dataset. Both offline regression tests and live Gemini evaluation use these files. The application sees only the inputs directory.

| File | Purpose |
| --- | --- |
| seed/procurement-v0.6.json | Shared suppliers, purchase orders, lines and receipts for the legacy evaluation. |
| seed/procurement.json | V1 suppliers, purchase orders, lines, receipts and emails. See [seed instructions](seed/README.md). |
| inputs/pdf and inputs/invoice.pdf | Text invoices. Several cases reuse the shared invoice with different evidence. |
| inputs/DEV-PRICE-*.json and inputs/DEV-CHAIN-01.json | Linked emails and agreements with references to existing orders. |
| inputs/format-smoke | Structured invoice parser checks. |
| expected/normalized.json | Expected extraction by filename. |
| expected/cases.json | Expected steps, holds, evidence and actions. Each scenario starts a fresh session. |

The five small XML fixtures directly under inputs support existing regression tests and manual demos. They are separate from the scored cases. The original archive is a backup. The evaluation tests apply the legacy application migrations and load the V0.6 procurement fixture.

For a new scenario, add the source invoice, record its normalized fields once and reference the input in the case steps. Keep related uploads in the same case for billing history. Use the same filename for reused inputs. Add procurement records only when the scenario needs them. Use a fresh disposable database when changing existing records. Keep future unseen evaluation cases separate from this development suite.

Dataset v2 adds case 21. Choose **Trace a price amendment** in the sample picker. The investigator starts with documents directly linked to the order, then searches for related documents by reference or keyword and fetches them by ID. The evaluation records queries, returned IDs and citations. Use the optional `--compare-single` switch to include the single-call baseline.
