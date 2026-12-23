# Engineering log

## 23 December 2026 - Invoice intake

We kept the first release to five tables. Original uploads live in PostgreSQL behind the invoice record so expiry removes the binary with the session. A separate object store would require coordinated cleanup. Revisit this choice if volume grows. Processing jobs use leases, a bounded retry count and row locking so model calls happen outside database transactions. A later milestone will add separate investigation and approval state.

The shared invoice schema accepts structured XML or a model transcription of text PDF content. XML is limited to 5,000,000 bytes. Unknown suppliers and missing fields trigger review warnings. We seed one synthetic supplier. The sample cases share a PDF and have different evidence for a later milestone. The application cannot access evaluation labels through its sample mount.

A container smoke test identified an HTTP client dependency missing from the runtime environment. Moving httpx into the runtime lock resolved the worker startup failure.

Verified locally with Docker Compose and PostgreSQL 17. The KoSIT 01.01a UBL and CII examples returned invoice 123456XX and the same gross total. A real Edge browser upload persisted across reloads. A second session received a 404 for the first session's invoice. Gemini returned INV-DEMO-001, SUP-001 via supplier matching, and EUR 1,428.00 for the sample. This is a smoke test, not an accuracy estimate. Hybrid invoice tests use generated fixtures. Public deployment and full compliance testing remain open.
