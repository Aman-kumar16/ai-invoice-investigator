# Changelog

## Unreleased V1

- [PR #22](https://github.com/Aman-kumar16/ai-invoice-investigator/pull/22) fixes cumulative billing when a sibling invoice line has a negative quantity or incompatible unit. It also improves validation, audit history, decision reasons, investigation evidence, and procurement labels.
- [PR #21](https://github.com/Aman-kumar16/ai-invoice-investigator/pull/21) adopts server-side Supabase secret keys with a temporary legacy fallback. A live probe reproduced Gemini HTTP 400 during final investigation synthesis. The fix removed decoder length constraints from the provider schema while retaining the complete local validation rules. The revised schema passed the synthetic live probe.
- [PR #14](https://github.com/Aman-kumar16/ai-invoice-investigator/pull/14) delivers the V1 sample workbench, procurement views, evidence inspection and human review. The backend image packages the catalogue metadata while the PDFs stay in private Storage.
- [PR #13](https://github.com/Aman-kumar16/ai-invoice-investigator/pull/13) establishes the V1 PostgreSQL schema, migrations, and synthetic scenario dataset.

## v0.6.0-alpha.1

The earlier demo included file uploads, matching, investigation, and corrective review actions. Its runtime and test fixtures use a separate schema and evaluation corpus. See the [tagged source](https://github.com/Aman-kumar16/ai-invoice-investigator/tree/v0.6.0-alpha.1) and the [historical release branch](https://github.com/Aman-kumar16/ai-invoice-investigator/tree/release/v0.6).

Earlier milestones introduced evidence-backed investigation in V0.3, human decisions and audit history in V0.4, and duplicate, missing-order, and additional-charge coverage in V0.5.
