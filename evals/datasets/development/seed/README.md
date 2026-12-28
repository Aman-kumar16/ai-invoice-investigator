# Development seed datasets

The procurement JavaScript Object Notation (JSON) fixture retains the original suppliers, purchase order (PO) numbers, line references, quantities, units, prices and receipt dates. Orders, lines and receipts have stable internal identifiers. The email corpus adapts the existing DEV-CHAIN-01 evidence into shared email records. Message MSG-102 contains the draft amendment terms, and MSG-104 states the sender's role. Email timestamps use synthetic noon Coordinated Universal Time (UTC) where the old fixture supplied dates only. Standalone messages have distinct synthetic thread identifiers.

The shared corpus includes the chain and separate price scenarios under distinct POs. Matching Portable Document Format (PDF) invoices for the new orders are deferred. The Version 0.6 evaluation uses `procurement-v0.6.json` with its existing PDFs and expectations. Both imports cover shared business records only.

Load `procurement.json` with the explicit V1 seed command. The first run on a migrated database loads 3 suppliers, 13 orders, 14 lines, 16 receipts and 14 emails. See the [database setup instructions](../../../../docs/DATABASE_SCHEMA.md#run-the-v1-database-locally).
