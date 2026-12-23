# Project 03 — Evaluation sample v0.1

Two entirely synthetic development-only twin cases. Not a real-world dataset or a legally compliant invoice example. The exact same text PDF is used for both cases; only supporting evidence differs. Each case must run in a clean, independent session, so it is not treated as a duplicate of the other case.

- `inputs/invoice.pdf`: shared incoming invoice.
- `inputs/DEV-PRICE-A.json` and `DEV-PRICE-B.json`: pre-existing business data and supporting communications.
- `expected/`: evaluator-only ground truth. Never load these labels into the application or model context.

Money is represented as decimal strings in EUR, prices exclude VAT. The example uses exact matching (zero tolerance). A formal PO amendment is still needed in A; the AP user cannot perform it. Both cases stay on hold.

Schema and labels are illustrative, not final architecture. These cases are visible development fixtures and must not be used as frozen holdout evaluation cases. Official XML and hybrid PDF fixtures are not bundled.

### Additional V0.2 matching inputs

Run `python generate_matching.py` in this directory to reproduce three minimal Universal Business Language (UBL) inputs. They exercise field extraction and matching, without claiming schema or tax compliance. Use a fresh session for independent cases. See the repository README for expected outcomes.
