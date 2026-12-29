---
title: ADR 11.1.0001 — An order hangs from a service the staff opened, copies name and price, never changes its items, and moves one status at a time under a version
description: Architecture Decision Record
when-use: Reference before letting an order be edited, before adding or reordering an order status, before closing a service with orders pending, before writing the public ordering route (Stage 11.4), or before replacing the provisional menu adapter
keywords: [adr, ordering, order, table-service, table-code, order-status, optimistic-version, price-snapshot, menu-port, author]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 11.1.0001
decision: 'Three aggregates: DiningTable (deactivated, never deleted, with a random replaceable code of at least 128 bits), TableService (opened by staff, closed only with no pending order) and Order (items immutable, name and price copied from a Menu port); an order moves received, preparing, ready, delivered one step at a time, or to cancelled before delivery, under a version the client sends; the author is an attendant account or the table; until Stage 11.4 the Menu adapter returns the name and price of the command.'
context_stage: 11.1-ordering-domain
bounded_context: ordering
---

# ADR 11.1.0001 — Table service and order

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 11.1, issue #354). That staff open the service and that name and price
are copied come from the roadmap and from
[ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) §4. The product parts of
§3 (no step back, cancel until delivery, no closing with orders pending) were applied as the
recommended option, are reversible, and are listed in the PR for the owner.

## Context

- Three people touch the same order: who takes it, who cooks it and who serves it.
- Stage 11.4 lets the customer order by the table's QR code, without login, through the same use case.
- The menu (Stage 11.3) is built at the same time, by another session; this Stage cannot read it.

## Decision

1. **Three aggregates, not one.** A service with its orders inside would make the kitchen moving one
   order conflict with the attendant placing another. The order repeats the table id of its service, so
   the kitchen reads the destination without a third lookup.
2. **The table code is drawn, not derived:** 128 bits from a cryptographic source, behind its own port
   (`TableCodeGenerator`), because an id generator promises uniqueness, not secrecy. The domain refuses a
   code shorter than 22 base64url characters. It is stored in clear: it is printed on the table, and the
   manager has to be able to print it again.
3. **Statuses move one step at a time and never back.** Cancelling is allowed until delivery. An order's
   items never change. A service closes only when no order is pending.
4. **The author is a value object:** an attendant with an account, or the table, with none. The use case
   derives it from the authorization, in one place. How a table code authorizes is the ADR of Stage 11.4.
5. **The menu is a port** (`Menu`), asked once, when the order is placed. Until Stage 11.4 its adapter
   (`InformedMenu`) returns the name and price that came in the command; then the adapter reads the
   `catalog` facade, and those two fields leave the port, the command and the request.
6. **Changing a status needs the version the person saw**, as in
   [ADR 9.1.0001](./9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md).

```
[decision:E] table-code-entropy — how hard must the code be to guess?
Escolha: 128 random bits · Alternativas: the table id (a UUID); a short readable code · Degrau (E): RFC
Base: RFC 6749 §10.10 "MUST be less than or equal to 2^(-128) and SHOULD be less than or equal to 2^(-160)"
Verificado: não verificado (§4.2) — quoted from rfc-editor.org/rfc/rfc6749.txt in this session; applied by analogy, the RFC speaks of OAuth tokens
Configuração candidata: 160 bits, at the cost of a denser QR code · Reversível: sim (rotate the codes)
```

## Alternatives considered

- Last write wins on status — rejected: the cancellation from the floor and "preparing" from the kitchen
  would erase each other.
- Editing the items of an order — rejected: the kitchen may already be cooking the old ones.
- Closing cancels what is pending — rejected: it hides food that was made and not charged.
- Storing only a fingerprint of the code, as for the setup token — rejected: the QR code could not be
  printed again without changing it.
- Do nothing — rejected: Stages 11.4 and 11.5 build on this model.

## Consequences

- **Declared limit:** a status set by mistake is not undone; the person cancels and places the order
  again.
- **Declared limit:** until Stage 11.4 whoever places the order states the price, and any login of the
  unit can place one.
- **Declared limit:** placing an order has no idempotency key; a repeated request places a second order,
  which is cancelled by hand.
- Moving a party to another table is not modelled: close and open again.

## References

- Issue #354; roadmap Stage 11.1; `docs/domain/ordering/table-orders.md`.
- HARDT, D. **RFC 6749**: the OAuth 2.0 authorization framework. IETF, 2012. §10.10.
- [ADR 11.1.0002](./11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md).

## Nota — o que a Stage 11.4 mudou

**2026-12-28 — issue #385 ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)).**
§Decision 5 está cumprido: o cardápio vem da fachada de `catalog`, e nome e preço saíram do port, do
command e do request; o limite "whoever places the order states the price" acabou. O cliente pede por
um use case próprio (`PlaceCustomerOrderUseCase`), e não pelo da equipe, como o §Context previa. O
pedido dele tem chave de envio; o da equipe continua sem. Nota *append-only*; o corpo acima não foi
editado.
