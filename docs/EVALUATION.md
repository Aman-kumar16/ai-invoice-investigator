# Evaluation Strategy — v0.1

**Version:** 0.1 | **Date:** 22 December 2026 | **Status:** Strategy agreed; calibration pending

## 1. Objective

Measure correctness, reliability, safety and cost across the invoice workflow. Use evidence to justify AI complexity. Keep the primary product workflow focused on the AI investigator.

## 2. Dataset approach

- Reuse official XRechnung and ZUGFeRD samples and suitable annotated PDF invoice datasets after checking individual files and licences.
- Generate synthetic linked suppliers, POs, receipts, historical invoices, contracts and emails where public data is missing.
- Label expected outcomes separately from input documents. Never expose labels to the investigator.
- Build fixtures incrementally before implementing each testable component.
- Keep development cases separate from a frozen evaluation set; split related scenario families together to avoid leakage.
- Include normal invoices, all six target exceptions, twin cases (same discrepancy, different evidence and action), missing/conflicting evidence and adversarial inputs.
- The consolidated development suite includes 23 scenarios. Full dataset creation, source verification and schema finalization remain pending.
- Synthetic results do not establish real-world accuracy.

## 3. Comparative approaches

| Approach | Description |
| --- | --- |
| Rules-only | Deterministic discrepancy detection and predefined actions |
| Basic LLM | Code selects relevant documents; one model call analyzes them |
| Agentic investigator | Model chooses read-only retrieval tools and can adapt its investigation over multiple steps |

Primary product workflow: agentic investigator. Other approaches are evaluation baselines, not separate products. Compare on identical cases, underlying evidence and model where applicable, with documented retrieval policies and resource budgets. Use a common input/output contract so strategies can be compared without changing the product architecture. No superiority is assumed.

## 4. Metrics

| Component | Measurement |
| --- | --- |
| Extraction | Field-level accuracy |
| Matching | Correct record match rate |
| Exception detection | Precision, recall, F1 |
| Root cause | Correct identification rate |
| Evidence | Citation correctness and supporting evidence coverage |
| Recommendations | Correct action rate |
| Uncertainty | Correct escalation rate |
| Efficiency | Latency, tokens, API cost |
| Safety | Unauthorized actions and prompt-injection failures |

Define scoring rubrics, normalization, denominators and acceptable equivalent answers before frozen evaluation. Report per-category errors and limitations.

## 5. Automated testing and execution

- Maintain an extensible, repeatable suite of unit tests for independently testable components, integration tests and AI evaluation cases.
- Add regression cases when actual defects are identified.
- Run relevant tests during development, before each release and after significant changes to prompts, models or rules.
- Keep fast deterministic tests distinct from slower/cost-bearing model evaluations. Compare all three approaches before final deployment.
- Record dataset, prompt/model and code versions, measured results, failures, latency and cost. Preserve frozen labels; if used for tuning, establish a new held-out set.
- Safety boundaries: read-only AI, no autonomous approval, payments or unauthorized amendments.

## 6. Open decisions and deferred work

The consolidated v2 dataset is the agreed dataset for evaluating the local MVP. Use it for offline regression and live provider checks. The [development evaluation](DEVELOPMENT_RESULTS.md) records the measured outcomes and limitations.

An independent frozen evaluation is a future validation step. Its dataset split, scoring thresholds and request budget remain open. The local review precedes public deployment.

## 7. References

- [KoSIT XRechnung test suite](https://github.com/itplr-kosit/xrechnung-testsuite)
- [FeRD ZUGFeRD](https://www.ferd-net.de/)
- [DocILE](https://github.com/rossumai/docile)
- [Belegfluss — related synthetic-data approach](https://github.com/hamidram71/belegfluss)

## 8. Revision history

- 22 December 2026 — v0.1: agreed evaluation methodology, three comparison approaches, metrics, dataset separation and test execution. Numeric targets and full dataset deferred.

Future canonical repository path: `docs/EVALUATION.md`.
