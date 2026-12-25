# Local release evaluation, 25 December 2026

The reported baseline used 22 synthetic scenarios, 26 upload steps and 20 unique documents across six exception types. Case 21 later added one scenario and one upload step using the existing invoice. These are visible development cases. Accuracy on unseen invoices remains open.

## Repeated checks

The offline suite ran all 26 steps successfully through intake and matching. It uses the supplied normalized fields for model transcription and parses the structured invoices directly. It also checks the documents against their targets and verifies which records the investigator can access.

The live evaluation used Gemini 3.5 Flash Lite (`gemini-3.5-flash-lite`), dataset commit `d3c273a`, PDF extraction at `c6377ba` and the paced runner at `645accb`. Each run reads each unique input once, reuses its transcription across cases and isolates billing history by case. The scorer compares decimal values numerically and text exactly. It checks supplier, order, matching status and issue types. The unknown supplier case accepts either a hold or review.

| Development run | Requests | Reported tokens | Matching steps completed correctly | Failures |
| --- | ---: | ---: | ---: | --- |
| Initial | 26 | 9,928 | 14/26 | Nine temporary extraction failures blocked ten scenarios. |
| Paced at five seconds between request starts | 27 | 16,659 | 25/26 | The first request hit HTTP 429 (rate limit). Case 01 succeeded in the initial run. |

All 26 steps produced the expected matching outcome at least once across both runs. Neither run completed every step. The paced run extracted 19 documents, including two structured inputs. Eighteen matched all normalized fields. The freight reason differed on case 11. The printed label reads ?Freight (Versandkosten)? and the answer key says ?Freight?. The scorer retained only the differing field name. The amount and hold were correct.

The two runs used 53 of the authorized 60 requests. Provider call time totaled 14.31 and 23.08 seconds respectively, excluding pacing and local processing. Token counts include reported usage only. Billing amounts were unavailable.

## Price advice

The three labeled price cases share one invoice. With an accepting email the reviewer should refer the order to Procurement. With a rejecting email they should request supplier correction. With no email they should seek clarification. Both runs gave the same scores.

| Approach | Correct action | Required evidence IDs present and prohibited IDs absent |
| --- | ---: | ---: |
| Fixed rule requesting clarification and citing the order | 1/3 | 1/3 |
| One model call with preselected order and mail | 3/3 | 3/3 |
| Application investigator choosing its sources | 3/3 | 3/3 |

The comparison checks the resulting action category and evidence identifiers. It does not measure free-text reasoning quality. These three cases give no measured accuracy advantage to the multi-step investigator. Missing or conflicting evidence beyond these inputs, adversarial documents, operational cost and an independent holdout remain future work.

### What the two AI approaches receive

For case 04A, invoice INV-DEMO-001 has 10 docking stations at €120 each against PO-001 at €100 each. That creates a €200 price difference. The order and EMAIL-A say Procurement accepted the price, though the order still needs a formal update.

The single call receives the discrepancy, order and email together, then recommends referring it to Procurement. The investigator first receives the discrepancy and available record names. It chooses the order and email, reads them, then recommends the same action. In case 04B the email rejects the increase, so both advise asking the supplier for a correction. In 04C no email is attached, so both advise clarification.
## Reproduction

Case 21 adds a synthetic chain of related documents. An earlier live investigation reached Gemini and failed on a later request with HTTP 503. That attempt established provider reachability only. The investigator now retries one explicit 503 per run, repeating the failed request after one second. The evaluation cap counts the extra request, and the scorer runs each approach once per case. The recovery and request limits are covered by mocked tests.

Run `uv run pytest -q` in backend for offline checks. For an explicitly budgeted live run with the provider configured, use `uv run python evaluate.py ../evals/datasets/development --max-requests 30` from backend. Add `--compare-single` for the single-call baseline or `--cases 21` to focus the run on the evidence chain. A fresh process gets its own cap. The runner stores the temporary database in memory and prints one JSON record per request, document, matching step and advice result. The application and model receive only invoice content and relevant records. Expected files are read by the scorer.

