---
title: ADR 10.1.0001 — A sales day is stored per unit and PDV code, and importing it again replaces it whole under a unit lock
description: Architecture Decision Record
when-use: Reference before writing sales from another source (Stage 10.2), before changing the pos schema or the read facade, or before consuming daily sales from inventory or the hub
keywords: [adr, pos, sales, import, replace, idempotency, advisory-lock, facade, pdv-code, personal-data]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.1.0001
decision: 'pos stores one row per unit and day (source, author, instant) and one row per product code sold that day, with exact decimals and no customer column; every source writes through one port method that replaces the given days whole in one transaction under a per-unit advisory lock; other modules read through a facade that speaks PDV codes and tells a day nobody imported from a day without sales.'
context_stage: 10.1-daily-sales-import
bounded_context: pos
---

# ADR 10.1.0001 — How a sales day is stored, replaced and read

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.1, issue #353). That the file comes first and Eyemobile later is the
owner's decision of 2026-12-28; that importing a day again replaces it is given by the issue. The rest
is closed by convention (record below).

## Context

- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) gives sales to `pos`,
  by the code the PDV uses, never by `catalog` id.
- Two writers are planned: the file (now) and the Eyemobile sync (client in Stage 10.2, writing from 10.3). Two readers:
  the stock depletion (9.6) and the hub (Step 8).
- A file usually brings several days. Two people may send the same day at the same time.
- No customer data may be stored (issue #353; the roadmap repeats it for 10.2).

## Decision

1. **Two tables.** `sales_days` has one row per restaurant, unit and day: `source` (`file` or
   `sync`), who sent it, when. `sales_day_products` has one row per product code of that day:
   code, name as sold, quantity `NUMERIC(12,3)`, amount `NUMERIC(14,2)`. There is no total column
   and no column about the customer.
2. **An empty day is a fact.** `sales_days` can have no products: the source said nothing was sold.
   No row means nobody imported the day. The file cannot express the first case; the sync can.
3. **One way to write**, `SalesDayRepository.replace_days`: the given days are deleted and inserted in
   one transaction, all or none; other days stay. The author is optional only for `sync`.
4. **The lock is of the unit**, not of the day (`pg_advisory_xact_lock`, the form of
   [ADR 4.4.0003](./4_4_0003-unit-lock-and-version-check-on-schedule-writes.md)). Two files with days
   in common in different orders would deadlock on per-day locks. The primary key still refuses a
   writer that skips the lock. There is no version check: the last one to enter wins, and the answer says which days were replaced.
5. **`SalesReadFacade`** gives the day by code, and the revenue per day in a range. `None` is a day
   nobody imported. `imported_at`, in both, identifies the import: a consumer that stored a
   calculation compares it for difference, not for "newer", because it is read before the lock. Its laws are in the contract suite. The edge in
   `.importlinter` and the wiring enter with the first consumer, as in `catalog`.

```
[decision:C] sales-day-model — how is a day stored so that file and sync share it, and re-import cannot add up?
Escolha: day + products, replaced whole under a unit lock · Alternativas: append-only imports with the latest one valid; upsert per product; lock per day; version check · Degrau (C): 1
Base: issue #353 ("reimportar o dia substitui") · ADR 0.0.0034 §2 (PDV code) · ADR 4.4.0003 (advisory lock) · ADR 3.3.0002 (no cross-BC FK) · PostgreSQL docs §13.2.1 "SELECT query (without a FOR UPDATE/SHARE clause) sees only data committed before the query began"
Verificado: sustenta (2026-12-28, evidence-verifier: the quote, the same rule for DELETE in that section, and the lock of ADR 4.4.0003); completeness read by decision-reviewer
Configuração candidata: keep the replaced versions as history · Reversível: sim (sales can be imported again)
```

## Alternatives considered

- **Append-only imports, the latest one valid** (the form of the stock ledger) — rejected: nobody asked
  for the history of a sales file, and every read would have to pick the valid import. The restaurant
  still has the file.
- **Upsert per product** — rejected: a product removed from the corrected file would stay sold.
- **Version check before replacing** — rejected: the sender did not read the day before sending it, so there is no version to compare.
- **`catalog` product id in the row** — rejected by ADR 0.0.0034 §2.
- Do nothing — rejected: 9.6 and the hub have no sales to read.

## Consequences

- A product sold twice on the same day under one code is one row. The PDV adapter sums before writing; the file
  is refused with the repeated line ([ADR 10.1.0002](./10_1_0002-the-sales-file-is-hostile-input.md) §3).
- A day imported by mistake, or into the wrong unit, can be replaced but neither removed nor set to
  zero by file, and what was there is gone: the file does not name its unit. Listed in the PR for the owner.
- Sending the same file again changes `imported_at` with the same sales. Inventory's ledger only grows, so
  Stage 9.6 compares the products before reversing a depletion.
- "Not in the future" is judged at UTC+14, so tomorrow's date passes from 7 am in Brasília. The exact
  answer needs the unit's timezone from the identity facade, which no module consumes yet; the edge was not worth
  it for a typing mistake.
- Nothing yet stops a file from replacing a synced day. Stage 10.3 writes the first synced day, and decides.

## References

- Issue #353; `docs/domain/pos/daily-sales.md`.
- POSTGRESQL. **Transaction Isolation**, §13.2.1. https://www.postgresql.org/docs/current/transaction-iso.html.
