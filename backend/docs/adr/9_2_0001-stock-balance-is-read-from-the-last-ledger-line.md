---
title: ADR 9.2.0001 — The stock balance is the running balance of the last line of an append-only ledger, written under a per-ledger lock
description: Architecture Decision Record
when-use: Reference before changing how stock is written or read, before storing the balance anywhere else, before adding an entry kind (invoice, sale), before changing the scale of a measure, or before refusing a negative balance
keywords: [adr, inventory, stock, ledger, balance, append-only, advisory-lock, decimal, negative-balance, reversal]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 9.2.0001
decision: 'Each (restaurant, unit, ingredient) has an append-only ledger numbered 1, 2, 3; every line stores the signed change and the balance after it, so the balance is read from the last line through the primary key and there is no second table to keep in step; the domain decides the line inside a callback the repository runs under a transaction advisory lock of that ledger; quantity is an exact Decimal with the scale fixed by the measure and excess decimals are refused; a negative balance is accepted and flagged; a mistake is undone by a reversal line.'
context_stage: 9.2-inventory-ledger
bounded_context: inventory
---

# ADR 9.2.0001 — Stock ledger and balance

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.2, issue #341). §1 and §2 are closed by measurement and by
precedent (class E/C). §4 is a product question that the issue left to the session: the recommended
option was applied, it is reversible, and it is listed in the PR for the owner.

## Context

- The issue asks for exact quantities, concurrent entries that lose nothing, and a count that
  adjusts the balance and records who and when.
- The balance is read far more than it is written: the stock screen reads every ingredient of a unit.
- A count needs the balance **of the instant it is written**, because it stores the difference.
- Stage 9.4 (invoice) and Stage 9.6 (sales) will write to the same ledger.

## Decision

1. **The balance is `balance_after` of the last line.** The primary key
   `(tenant_id, unit_id, ingredient_id, number)` is the index that finds it, read backwards.

   Measured on 2026-12-28, PostgreSQL 16.14, synthetic data: 1,920,000 lines (4 units, 300
   ingredients, 1,600 lines each, about three years of use), warm cache, one unit's 300 balances:

   | Reading | One unit (300) | One ingredient |
   |---|---|---|
   | `SUM(delta)` over the ledger | 280 ms (207 ms with a covering index) | 8.2 ms |
   | last line through the primary key | 12.9 ms | 0.1 ms |
   | separate balance table | 0.2 ms | — |

   The sum grows with the history; the last line does not. The separate table is faster still, but it
   is a second source that a defect can leave out of step, for a gain no one would notice.
2. **The domain decides the line; the port decides when.** `record(address, decide)` locks the ledger
   (`pg_advisory_xact_lock`, as in ADR 4.4.0003), reads its position, calls the pure function
   `decide(position)` and inserts what it returns, in one transaction. The lock is per ledger, so
   different ingredients or units do not queue. A writer that skipped the lock would hit the primary
   key, not lose a line.
3. **Quantity is an exact `Decimal`, with the scale of the measure:** kg and l 3 places, g and ml 0,
   piece 2 (half a unit exists). Excess decimals are **refused, not rounded**: rounding would hide a
   typing mistake. On the wire it is text; in the database, `NUMERIC(20, 3)`. Widening a scale later
   is safe, narrowing is not. The measure of an ingredient never changes, since it would rewrite the
   meaning of its history: delete the unused ingredient and create another.
4. **A negative balance is accepted and flagged** (`negative: true`), not refused. It happens when a
   receipt was not recorded; refusing the loss would lose a true fact and stop the kitchen, and the
   next count corrects it. A counted quantity is never negative.
5. **Nothing is edited or deleted.** A receipt or loss recorded by mistake is undone by a `reversal`
   line for the whole quantity, once. It is refused when a count came later, because the count already
   corrected the balance and the reversal would spoil it. A count is not reversed: count again.
6. **External origins come with their Stage.** `kind` is a closed set (`receipt`, `loss`, `count`,
   `reversal`). Stage 9.4 and Stage 9.6 each add their own kind, their own reference column and the
   key that stops the same invoice or day from entering twice, in their own migration, replacing
   `ck_stock_entries_kind_known` and `ck_stock_entries_delta_matches_kind`. No column is reserved now.

```
[decision:E] balance-read — sum the ledger or keep the balance?
Escolha: running balance on each line, read from the last one · Alternativas: SUM on read; separate balance table updated in the same transaction · Degrau (E): measurement
Base: the table of §1 (EXPLAIN ANALYZE, PostgreSQL 16.14 of the worktree, synthetic volume)
Verificado: não verificado (§4.2) — a measurement of this session, not a quoted source; `test_o_saldo_e_lido_pelo_indice_da_chave` pins the plan
Configuração candidata: separate balance table, if one unit ever has thousands of ingredients · Reversível: sim (it is derived from the same lines)
```

## Alternatives considered

- Sum on read — rejected: 20 times slower at three years of data, and it keeps growing.
- Separate balance table — rejected: a second mutable source, for 12 ms.
- Optimistic version with retry — rejected: two people entering stock would get a refusal for a
  conflict that has one right answer, which is to run one after the other.
- Refuse a negative balance — rejected: see §4.
- Do nothing — rejected: Stages 9.4 to 9.7 write to and read from this ledger.

## Consequences

- The balance cannot diverge from the ledger, and any past balance is one line away.
- An entry cannot be inserted in the past: `recorded_at` is the instant of recording. "Redo the day"
  (Stage 9.6) is a reversal plus a new entry, and has to decide what to do when a count came between.
- **Declared limit:** the POST routes have no idempotency key. A request repeated after a lost
  response records twice, and the person undoes it with a reversal.
- The chain of balances from one line to the next is guaranteed by the lock and the domain, with
  tests; the `CHECK`s cover only what one line shows.

## References

- Issue #341; roadmap Stage 9.2; `docs/domain/inventory/stock-ledger.md`.
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 4.4.0003](./4_4_0003-unit-lock-and-version-check-on-schedule-writes.md),
  [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md).

## Supersessão parcial

**2026-12-28 — "Excess decimals are refused, not rounded" (§3) superada em parte pelo
[ADR 9.4.0001](./9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md) §4.** Vale
para a quantidade digitada; a conversão do item da nota de compra arredonda uma vez, no fim.

**2026-12-29 — "the POST routes have no idempotency key" (§Consequences) superada em parte pela issue
#426.** `POST …/receipts` e `POST …/losses` aceitam `request_id`, um UUID opcional, no modelo do
[ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)
§3. Ele fica em `stock_entries.request_key`, único por livro (`uq_stock_entries_request`, parcial), e
`record` o procura com o livro já travado. A repetição responde com o lançamento gravado, sem lançar e
sem avisar (L-SE7 e L-SE8), também para outra conta e depois de um estorno; com outro tipo, quantidade
ou observação é 409 `entry_request_reused`. Sem a chave, tudo segue como antes: o limite continua
valendo para quem não a manda. A chave é por livro, e não por unidade, porque é o livro que o lock
protege; mandada a outro insumo, ela é outra. A contagem e o estorno ficam sem chave: contar de novo
grava a diferença zero, e o segundo estorno já é recusado.
