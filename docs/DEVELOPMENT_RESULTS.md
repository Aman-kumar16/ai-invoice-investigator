# Local release evaluation, 25 December 2026

The reported baseline used 22 synthetic scenarios, 26 upload steps and 20 unique documents across six exception types. Case 21 later added one scenario and one upload step using the existing invoice. These are visible development cases. Accuracy on unseen invoices remains open.

## Local MVP live evaluation on consolidated v2

The full pass and targeted follow-ups covered all 23 scenarios and all 27 upload steps using Gemini 3.5 Flash Lite. The full pass matched 25 of 27 steps. Gemini returned HTTP 503 during PDF extraction for cases 06 and 15. Both blocked steps matched on targeted reruns. Across the runs, all 27 steps matched the expected supplier, order and matching outcome. Nineteen of 20 unique documents matched all scored extraction fields. Case 11 differed only in the freight description. Its charge amount and hold matched.

| Approach | Correct action across the four labeled price cases | Required citation IDs present |
| --- | ---: | ---: |
| Fixed rules | 1/4 | 1/4 |
| One model call with preselected evidence | 4/4 | 4/4 |
| Investigator with evidence retrieval | 4/4 | 4/4 |

These are observed outcomes across the full pass and targeted reruns, including changes made in response to case 21. The first investigator attempt stopped before reading search results. Later attempts showed that finding the decisive message and citing the draft were separate failure modes. The final implementation starts with explicitly order-linked correspondence and gives the model another turn after a lookup. It asks for the draft and the original decision as separate citations. On the final case 21 run, Gemini returned HTTP 503 during investigation. The retry succeeded. The investigator followed `AM-047` to `RV-318`, cited `PO-001`, `AM-047` and `MSG-104`, and recommended supplier correction.

The full pass and three focused reruns used 55 provider requests, including three HTTP 503 responses, 44,754 reported tokens and 90.72 seconds of provider call time, excluding pacing and local processing. Billing amounts were unavailable. The synthetic cases were visible during development and support local MVP review. The comparison does not establish accuracy on unseen invoices or an advantage over the single-call baseline.

## Earlier development checks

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

The investigator retries one explicit HTTP 503 per run, repeating only the failed request after one second. The evaluation runner retries a temporary extraction failure once per invoice. The evaluation cap counts each provider attempt. Mocked tests cover these retry limits.

Run `uv run pytest -q` in backend for offline checks. For a budgeted live comparison with the provider configured, run `uv run python evaluate.py ../evals/datasets/development --max-requests 38 --compare-single` from backend. To focus a rerun, pass case IDs as a quoted list such as `--cases "06,15,21"`. A fresh process gets its own cap. The runner stores the temporary database in memory and prints JSON records for provider attempts, extracted documents, matching steps and advice. Expected files are read by the scorer.

