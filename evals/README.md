# V1 scenario package

The [development dataset](datasets/development) contains nine scenarios and eleven synthetic invoices. S03 uses two sequential invoices, S07 has two variants, and S08 reuses one file. The seed includes ten purchase orders (POs), including a distractor, and uses fictional Value Added Tax (VAT) identifiers.

- `seed/procurement.json` contains the shared business rows. Use the [V1 database runbook](../docs/V1_DATABASE_RUNBOOK.md) to load them.
- `sample_catalogue.json` lists the display metadata and private Storage object keys. Upload the PDF fixtures separately during environment setup.
- `expected/cases.json` contains test expectations. Keep it outside the runtime.
- The [scenario tickets](../docs/scenarios) describe the acceptance criteria. [Future drafts](future-scenario-ticket-drafts.json) cover later work.

The [Version 0.6 evaluation dataset](legacy-v0.6/README.md) supports the current application and its regression suite. V1 application behavior will be verified as the workflow is implemented. Open workflow decisions include job requeue for manual investigation, prior-billing reservations, and human resolution.
