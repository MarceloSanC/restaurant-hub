---
title: ADR 12.5.0001 — Own-delivery orders of the PDV enter once, on request, and never overwrite the delivery
description: Architecture Decision Record
when-use: Reference before changing what is read from a PDV order, before syncing orders on a schedule, before letting an import edit a delivery, or when Stage 10.6 validates the Eyemobile guesses
keywords: [adr, delivery, pos, eyemobile, orders, import, idempotency, cancellation, personal-data, facade, provider, ifood]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 12.5.0001
decision: 'delivery reads the own-delivery orders of a day through a new pos facade over GET /orders (delivery_type 2 and provider 0), creates one pending delivery per order that never came before, closes the pending ones cancelled in the PDV, only reports the ones that had left, and keeps the order identifier in its own table so that nothing comes twice, not even after the customer data is erased.'
context_stage: 12.5-delivery-orders-from-pos
bounded_context: delivery
---

# ADR 12.5.0001 — How PDV orders become deliveries

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (Stage 12.5, issue #415). The acceptance of the issue gives: no duplicate, no edition or
outcome undone, orders left out with a reason, cancellation before and after leaving, and only the customer data the
delivery already keeps. That app orders stay out is the owner's decision of 2026-12-28. The product choices of §7 are
recommended options, reversible, listed in the PR for the owner.

## Context

- The only source is the public specification 1.10.0, the same file of
  [ADR 10.2.0001](./10_2_0001-eyemobile-sales-are-read-by-shift-day-with-the-guesses-in-one-module.md). Nobody has
  called the API.
- **What it states.** `GET /orders` describes `delivery_type` (2 is delivery) and `provider` (0 is Eyemobile, 1 is
  iFood). `GET /transactions` has the address of a delivery and no origin: there, an app order looks like an own one.
- **What it does not.** `GET /orders` takes no filter and documents no order. An order has no date, total, payment or
  cancellation: date, value and status belong to its items, one more request per order. Nothing links an order to a transaction.
- ADR 10.2.0001 §3 drops every customer field of the sale.

## Decision

1. **A port of its own, `DeliveryOrderFeed`**, beside `SalesFeed`, whose law of never returning customer data stays
   whole. It returns name, phone, address and delivery note, only of own deliveries in the interval. Document,
   e-mail and the `customer` object are never read. No `repr`, error or log carries any of it.
2. **Own delivery is `delivery_type` 2, `provider` 0 and the linked shop.** An order without either field fails the read.
3. **The guesses live in `delivery_order_assumptions.py`** (P1 to P4, `docs/domain/pos/daily-sales.md` §8). The one that could lose
   orders silently is the order of the list, newest first: the read stops early only after eight earlier orders in a
   row, with every date read so far in descending order (one hour of slack), counting the linked shop alone, since the
   list may be grouped by shop. It fails if sixty earlier ones show no such order. Otherwise it reads to the end.
4. **`delivery` asks, `pos` answers.** `PosDeliveryOrderFacade`, one new pair in `bc-independence`:
   `delivery.adapters.out.pos` → `pos.application.facade`. The PDV is read whole before anything is written.
5. **Each order enters once per unit.** `delivery_pos_orders` has the order as primary key and points to the
   delivery. An order already there changes nothing here, whatever changed there. The row stays after the
   customer data is erased, so an erased order never returns.
6. **A sale cancelled in the PDV** closes the pending delivery as not delivered, `cancelled`, and drops it from the run being
   planned. If it is en route or delivered it only comes back in a list. The cancellation acts only the first time it is seen, also when
   it was only reported: if a person puts the delivery in another run afterwards, the next import does not undo it.
   No version is asked, an exception to ADR 12.1.0001 §4: the state is read again under the lock.
7. **On request, one day at a time**, today or yesterday in the unit, by whoever has `manage_deliveries`
   ([ADR 12.2.0001](./12_2_0001-one-unit-permission-and-the-unit-calendar-day.md)). The delivery counts as typed at the
   import: day and 90-day retention run from there. An order awaiting payment, without an address, without a name or with
   an address over the limit stays out, with the reason. An invalid phone is dropped; a long name or note is shortened.
8. **One transaction under a lock of the unit's imports**; deliveries are locked by id, as in
   [ADR 12.3.0001](./12_3_0001-a-run-copies-the-outcome-the-delivery-decided.md) §3.
9. **Errors say what to connect**: 409 `pos_keys_needed` or `pos_shop_needed`, 503 and 502 as in
   [ADR 10.5.0001](./10_5_0001-pdv-products-are-previewed-then-created-or-linked-never-overwritten.md) §6.

```
[decision:E] own-delivery-source — which route tells an own delivery from an app one?
Escolha: GET /orders, delivery_type 2 and provider 0 · Alternativas: GET /transactions with transaction_delivery (no origin)
Base: Eyemobile API 1.10.0, `GET /orders`: table of delivery_type and of provider; schema Order, both required
Verificado: sustenta (2026-12-29, evidence-verifier, specification 1.10.0); completeness read by decision-reviewer
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] order-enters-once — what keeps a repeated or simultaneous import from duplicating or undoing?
Escolha: table order → delivery, primary key (tenant, unit, order), insert only · Alternativas: column on deliveries (grows the entity of every typed delivery); compare name and address (two equal orders are legitimate, and erasure removes them) · Degrau (C): 1
Base: ADR 12.1.0002 (what was erased does not return) · ADR 10.1.0001 (advisory lock per unit) · measured in `test_pos_import_concurrency.py`
Verificado: parcial→corrigido — completeness by decision-reviewer, 2026-12-29: a cancellation seen while en route was applied later, on the retry
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- **`GET /transactions`** — rejected: iFood orders could enter as own deliveries, against the owner's decision.
- **Update the delivery when the order changes in the PDV** — rejected: it would undo what a person corrected here.
- **Create the delivery without an address and let someone fill it** — rejected: the domain requires it, and the issue asks
  for a list.
- **Extend `SalesFeed`** — rejected: the daily sale must go on without any customer data.
- **Automatic sync** — out of the issue.
- Do nothing — rejected: every order would be typed twice.

## Consequences

- **The amount is the sum of the items, and the PDV does not say whether it was paid**, nor the delivery fee unless it is an item.
  The person checks before dispatching.
- **A cancellation is only seen when the day the order was registered is imported.** Yesterday's order cancelled today asks for
  yesterday. An order scheduled for days ahead enters only if imported by the day after it was registered, in the list of
  the day of the import, and its later cancellation does not arrive.
- The cancellation is read from the items. If cancelling the sale at the till does not change them, §6 never acts (P3).
  If the PDV marks "awaiting payment" on what is paid at the door, those orders stay out, with that reason (P6).
- An order someone already typed here comes in as a second delivery: nothing links the two.
- An order without any item is ignored without a reason, since it has no date.
- If deliveries registered at the till are not in `/orders`, the import returns nothing. Only a real key tells (10.6).
- One request per own delivery, besides one in every twenty other orders of the shop, inside the 50 s of the client: a very busy
  day can end in 503, with nothing written.
- Order identifiers are assumed unique in the account. Changing the account of the restaurant could make a new order
  look like an old one; linking the shop to another unit makes that day's orders enter there too.
- `order_id` outlives the customer data. It identifies nobody here, and does in the PDV, where the restaurant is the controller.

## References

- Issue #415; `docs/domain/delivery/own-deliveries.md` §10; `docs/domain/pos/daily-sales.md` §8.
- EYEMOBILE. **Eyemobile API**, version 1.10.0. https://docs.eyemobile.com.br/docs.json. Accessed: 29 Dec.
  2026. SHA-256 `f409c722d81c92a07cfeb179b9bd034bd3694c9939a02703a70ceb6f345a1a87`.
