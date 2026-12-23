# Engineering log

## 23 December 2026 - Invoice intake

We kept the first release to five tables. Original uploads live in PostgreSQL behind the invoice record so expiry removes the binary with the session. A separate object store would require coordinated cleanup. Revisit this choice if volume grows. Processing jobs use leases, a bounded retry count and row locking so model calls happen outside database transactions. A later milestone will add separate investigation and approval state.

The shared invoice schema accepts structured XML or a model transcription of text PDF content. XML is limited to 5,000,000 bytes. Unknown suppliers and missing fields trigger review warnings. We seed one synthetic supplier. The sample cases share a PDF and have different evidence for a later milestone. The application cannot access evaluation labels through its sample mount.

A container smoke test identified an HTTP client dependency missing from the runtime environment. Moving httpx into the runtime lock resolved the worker startup failure.

Verified locally with Docker Compose and PostgreSQL 17. The KoSIT 01.01a UBL and CII examples returned invoice 123456XX and the same gross total. A real Edge browser upload persisted across reloads. A second session received a 404 for the first session's invoice. Gemini returned INV-DEMO-001, SUP-001 via supplier matching, and EUR 1,428.00 for the sample. This is a smoke test, not an accuracy estimate. Hybrid invoice tests use generated fixtures. Public deployment and full compliance testing remain open.

## 23 December 2026 - Three-way matching

A purchase order and its lines are shared immutable demo records. Each goods receipt row references an order line. The application stores a matching snapshot with the invoice so the register and detail view agree after a reload. The job state remains independent. This keeps the initial implementation simple while investigation and resolution are pending.

The first version uses the fixtures' exact prices and units. For each line, sum the invoice quantities, then compare with the smaller of ordered and received quantities less prior matches in this session. A PostgreSQL order lock serializes concurrent checks. A held or uncertain invoice does not consume quantity. Approval, duplicates, multi-order allocation, external billing history, allowances and price basis conversions remain outside this increment. A description difference or inconsistent amount requires review. Net price differences use the invoiced quantity and are displayed to cents for the euro demo.

The two development PDF scenarios share procurement data. The matching algorithm does not read email evidence or answer labels. The second synthetic order provides a missing-receipt case. Browser checks against PostgreSQL verified a EUR 200 price hold on the first PDF, a quantity hold, a missing receipt and a partial match. The price hold persisted on reload.
