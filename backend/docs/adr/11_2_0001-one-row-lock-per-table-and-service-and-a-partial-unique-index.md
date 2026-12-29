---
title: ADR 11.2.0001 — Opening and closing decide under a row lock, a partial unique index keeps one open service per table, and order status is written under a version
description: Architecture Decision Record
when-use: Reference before adding a write to ordering, before locking a table and a service in the same transaction, before writing the public ordering route (Stage 11.4), before storing the table code differently, or before changing what the kitchen queue reads
keywords: [adr, ordering, postgres, row-lock, for-update, partial-unique-index, optimistic-version, kitchen-queue, table-code, concurrency]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 11.2.0001
decision: 'Opening a service and changing a table lock the table row; placing an order and closing a service lock the service row; the domain decides inside that transaction. A partial unique index on open services is what refuses the second opening. Order status is a compare-and-set on the version, answered 409 with the reason. The table code is stored in clear and unique across restaurants. The kitchen queue reads a partial index of pending orders.'
context_stage: 11.2-ordering-staff-api
bounded_context: ordering
---

# ADR 11.2.0001 — Ordering persistence under concurrency

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 11.2, issue #354). Every item is class E or C: closed by tests against
PostgreSQL and by precedent.

## Context

- The issue asks for one open service per table, also under concurrency, and for two people changing the
  same order not to run over each other.
- The rules read one row and write another: closing depends on the orders, deactivating a table depends
  on its services. In `READ COMMITTED`, two transactions can each read a state the other is changing.

## Decision

1. **The row that both sides share is locked first** (`SELECT ... FOR UPDATE`), then the rest is read,
   then the domain decides, in one transaction:

   | Operation | Locks |
   |---|---|
   | open a service, rename, deactivate or rotate the code | the table |
   | place an order, close a service | the service |

   No operation locks both, so they cannot deadlock. A row lock, and not the advisory lock of
   [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md), because
   here the row always exists.
2. **`uq_table_services_open_table` is what refuses the second opening:** a unique index on
   `(tenant_id, unit_id, table_id)` only over rows with `closed_at IS NULL`. It holds even for a writer
   that skips the lock.
3. **Order status is a compare-and-set:** `UPDATE ... WHERE version = <the one the person saw>`. The second
   person gets 409 `order_version_conflict` and reads the order again. The items are written once.
4. **The table code is stored in clear and is unique in the whole system.** The customer's route will
   arrive with the code alone, without a restaurant.
5. **The kitchen queue reads `ix_orders_pending`,** a partial index over the three pending statuses, so
   its size follows the open orders and not the history. It is not paginated.
6. **Every route is under `/units/{unit_id}`,** and the unit of the path is the authorized one. A table,
   service or order of another unit is 404, as if it did not exist.

## Alternatives considered

- Only the partial index, without locks — rejected: it does not stop an order from entering a service
  that is closing, nor a table from being deactivated while it is opened.
- `SERIALIZABLE` with retry — rejected: every writer would need the retry loop, for two rules that one
  row lock covers.
- A column `open_service_id` on the table — rejected: a second source for what the index already says.
- Do nothing — rejected: the acceptance criteria are about concurrency.

## Consequences

- Two orders for the **same** service are placed one after the other; other tables do not wait.
- Stage 11.4 places the customer's order through the same `place`, so it inherits the closing rule.
- The menu is read outside the transaction, so the `catalog` adapter never holds the lock.
- **Declared limit:** the queue is read by polling; there is no push to the kitchen screen.

## References

- Issue #354; roadmap Stage 11.2; `docs/domain/ordering/table-orders.md`.
- `tests/integration/features/ordering/adapters/out/postgres/test_ordering_concurrency.py`.
- [ADR 11.1.0001](./11_1_0001-orders-hang-from-an-attendant-opened-service-and-never-change-their-items.md),
  [ADR 3.3.0001](./3_3_0001-staff-schema-tenant-scoping-and-composite-fk-cerco.md).

## Nota — rotas fora de `/units/{unit_id}`

**2026-12-28 — Stage 11.4, issue #385 ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)).**
As três rotas do cliente ficam em `/table-ordering`, sem unidade no endereço. O pedido dele entra pelo
mesmo `place`, sob o mesmo lock, que passa a conferir também a chave do envio
(`uq_orders_service_request`). Nota *append-only*; o corpo acima não foi editado.
