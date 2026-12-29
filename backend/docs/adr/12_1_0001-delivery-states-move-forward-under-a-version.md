---
title: ADR 12.1.0001 — A delivery only moves forward, every write names the version it decided on, and couriers are never deleted
description: Architecture Decision Record
when-use: Reference before adding a delivery state or transition, before letting another actor (run, courier link, PDV) move a delivery, or before deleting a courier
keywords: [adr, delivery, courier, state-machine, transition, optimistic-lock, version, not-delivered-reason, soft-state]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 12.1.0001
decision: 'A delivery goes pending → en route → delivered, or not delivered with a closed reason from pending or en route; finished states are final; the entity owns the transitions and does not know who acts; every write is conditional on the version the caller saw; a courier belongs to one unit and is deactivated, never deleted.'
context_stage: 12.1-delivery-domain
bounded_context: delivery
---

# ADR 12.1.0001 — Delivery states, concurrency and courier lifecycle

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 12.1, issue #355). States and the need for a reason are given by the
issue. Two product parts were applied as the recommended option and are listed in the PR for the
owner: finishing a pending delivery as not delivered, and the list of reasons.

> Two points were revised by
> [ADR 12.3.0001](./12_3_0001-a-run-copies-the-outcome-the-delivery-decided.md): a not-delivered
> delivery goes back to pending when it enters another run, and the run repository writes several
> deliveries in one transaction, without a unit of work.

## Context

- Issue #355: an invalid transition is refused, simultaneous changes do not overwrite each other, and
  deactivating a courier keeps the courier's history.
- Runs (12.3), the courier link (12.4) and orders from the PDV (12.5) will move or create the same
  deliveries, with other actors.
- `catalog` already edits under a version ([ADR 9.1.0001](./9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md)).

## Decision

1. **The entity owns the state machine.** `dispatch`, `complete` and `fail` are methods of `Delivery`
   that return the next instance or raise `InvalidDeliveryTransitionError`. None takes an actor, so
   12.3 and 12.4 reuse them with their own authorization.
2. **`pending → not_delivered` is allowed.** An order may be cancelled before it leaves; without it, a
   pending delivery could only be closed by faking a dispatch. Finished states are final.
3. **The reason is a closed list**: `customer_absent`, `address_not_found`, `customer_refused`,
   `cancelled`, `other`. Free text would hold customer data that survives erasure
   ([ADR 12.1.0002](./12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md)).
4. **One version per delivery and per courier.** Every write carries the expected version, and the
   repository writes only over the immediately previous one, in one conditional `UPDATE`. When nothing
   was written, it reads the current version to tell "does not exist" from "changed". Data erasure also
   raises the version, so an edit in progress cannot bring erased data back.
5. **A courier belongs to one unit** and is never deleted. Dispatch requires an active courier of the
   unit. Deactivation does not touch deliveries en route, so a dispatch that races with a deactivation
   ends in a state that dispatching just before would also produce: no lock spans the two.

```
[decision:C] delivery-failure-reason — free text or closed list for a delivery that was not made?
Escolha: closed list with "other" · Alternativas: free text (may name the customer, would have to be erased with the rest); list plus free text (same) · Degrau (C): 2
Base: Lei 13.709/2018 art. 6º, III "limitação do tratamento ao mínimo necessário para a realização de suas finalidades"
Verificado: sustenta — evidence-verifier, 2026-12-28
Configuração candidata: reasons per restaurant · Reversível: sim (a new reason is a CHECK change)
```

```
[decision:C] delivery-concurrency — how do two simultaneous changes to one delivery not overwrite each other?
Escolha: optimistic version sent by the client · Alternativas: check only the state (an edit and a dispatch would both pass, over data one of them did not see); row lock during the request (does not cover what the person saw on the screen) · Degrau (C): 1
Base: ADR 9.1.0001 (products edited under a version, with the same conditional write) · ADR 4.8.0001 (settings written under a version)
Verificado: sustenta — project sources only; completeness by decision-reviewer, 2026-12-28
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Courier as an employee of `staff` — rejected: couriers may not be employees, and ADR 0.0.0034 gives
  the courier to `delivery` without an edge to `staff`.
- Reopening a finished delivery — rejected for now: a new delivery records the second attempt, and the
  first keeps its times.
- Do nothing (a free status field) — rejected: any order of states would be accepted.

## Consequences

- A wrong click on "delivered" cannot be undone, and the courier of a delivery en route cannot be
  changed. Both need a new transition if the pilot asks for them.
- **There is no record of who changed a delivery**: the times and the courier stay, the account does
  not. The issue does not ask for it; a trail would come before the courier link, when a second kind
  of actor appears.
- A run (12.3) dispatches by calling the same transition per stop; its order and grouping are new
  data, not new states. Several deliveries in one request are several writes, which need a unit of work
  (`check_layout.py`, rule 10): 12.3 creates it, and decides what one conflict does to the others.
- The courier link (12.4) must re-read the delivery to know the version it acts on.

## References

- Issue #355; `docs/domain/delivery/own-deliveries.md` §3 and §4.
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md).

## Nota — criar entregador e entrega aceita a chave do envio

**2026-12-29 — issue #437.** `POST …/couriers` e `POST …/deliveries` aceitam `request_id`, um UUID opcional,
no modelo do [ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)
§3 e da nota da issue #426 no [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md). Ele
fica em `request_key`, único por unidade (`uq_couriers_request` e `uq_deliveries_request`, parciais, migration
`0037`), e a repetição responde 201 com o que já foi criado, também quando os dois envios chegam juntos (L-CO4 e
L-DE6). Sem a chave, cada envio cria.

Uma diferença para os outros dois casos: o pedido e o lançamento não mudam, e a entrega e o cadastro mudam. A
mesma chave com outro conteúdo é 409 `delivery_request_reused` ou `courier_request_reused` **enquanto o registro
está na primeira versão**; depois disso não há com que comparar, e a repetição recebe o registro como está.
Guardar o primeiro envio, ou um resumo dele, seria outra cópia do dado do cliente a apagar no prazo do
[ADR 12.1.0002](./12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md). Nota *append-only*; o corpo
acima não foi editado.
