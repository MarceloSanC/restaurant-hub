---
title: ADR 12.3.0001 — The delivery decides its state, the run copies the outcome, and both are written in one transaction
description: Architecture Decision Record
when-use: Reference before changing how a delivery leaves or ends, before letting another actor (courier link) settle a stop, before adding a write over several deliveries, or before changing the map link
keywords: [adr, delivery, run, stop, state-machine, optimistic-lock, partial-unique-index, transaction, retry, google-maps, map-link]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 12.3.0001
decision: 'A run is an ordered list of deliveries for one courier; the delivery owns its state and the stop copies the outcome; the single-delivery routes keep their contract and act through the run, so a lone dispatch is a one-stop run; the run repository writes the run and its deliveries in one transaction, all or nothing; a partial unique index keeps a delivery in at most one open run; a not-delivered delivery goes back to pending when it enters another run.'
context_stage: 12.3-delivery-runs
bounded_context: delivery
---

# ADR 12.3.0001 — Delivery runs beside the single-delivery routes

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 12.3, issue #386). The retry, the order of stops and the four refusals
are given by the issue. Product parts applied as the recommended, reversible option are listed in the
PR for the owner. Revises two points of
[ADR 12.1.0001](./12_1_0001-delivery-states-move-forward-under-a-version.md): "finished states are
final" and "12.3 creates a unit of work".

## Context

- Issue #386: a delivery is never in two open runs, even with simultaneous requests; a run ends with
  its last outcome; a delivery that was not made can go in another run.
- `dispatch`, `completion` and `failure` of one delivery are already published routes (12.2). Two
  paths that end the same delivery could disagree about it.
- The courier link (12.4) will settle stops with another actor.

## Decision

1. **One source of state.** `Delivery` decides whether it may leave or end. The stop has no state
   machine: it copies outcome, reason and time from the closed delivery. The run is `planned →
   en_route → finished`, or `planned → cancelled`; the last outcome finishes it.
2. **The single routes stay, unchanged in contract, and act through the run.** A lone dispatch creates
   a one-stop run already en route. A lone completion or failure also settles the stop of the open run
   that holds the delivery, in the same transaction; failing a pending delivery drops its stop from the
   planned run. A lone dispatch of a delivery held by a planned run is refused.
3. **One transaction inside the run repository**, not a `UnitOfWork`: `add` and `update` receive the
   run and the deliveries it changes, and one conflict refuses all. Locks are taken in one order:
   deliveries by id, the ones being removed included, and then the run. Without the removed ones, two
   runs swapping deliveries would wait for each other on the index of item 4. `close_delivery` re-reads the run after locking it, so two
   outcomes at the same time both count.
4. **A partial unique index** on `delivery_id` where the stop is `active` (its run is planned or en
   route) is what refuses the second open run.
5. **Entering a run takes a not-delivered delivery back to `pending`** (`include_in_run`). The first
   attempt stays in the stop of the first run. Entering raises the version even of a pending delivery,
   so whoever was about to cancel it without seeing the run is refused. The request names the version
   seen of each delivery, so an outdated screen cannot bring back what someone else just cancelled. A
   delivery whose customer data was erased is refused here and in `dispatch`, also the lone one. It can enter another run only after its run
   finishes: that is the literal reading of the issue.
6. **Courier and stops change only while planned**, in one `PUT` with the whole ordered list.
7. **Settling a stop asks for no version**: the guard is the stop still waiting for an outcome.
   `settle_stop` has no authorization; each caller authorizes its own actor first. Under the lock it
   refuses when the delivery is, by then, in another run, which the caller was not authorized for.
8. **The map link is computed in the response** from the address alone, percent-encoded, and is neither
   stored nor called by the server.

```
[decision:C] run-delivery-consistency — how do the single-delivery routes and the run never disagree about a delivery?
Escolha: the delivery decides, the stop copies it in the same transaction · Alternativas: remove the single routes (breaks a published contract, and one delivery would take two requests to leave); derive the outcome from the delivery (a retry would rewrite the first run) · Degrau (C): 1
Base: ADR 12.1.0001 §1 "The entity owns the state machine" · ADR 11.2.0001 and ADR 4.3.0004 (one repository method, one transaction)
Verificado: parcial→corrigido — completeness by decision-reviewer, 2026-12-28: version per stop, lock of removed deliveries, run checked under the lock
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] one-open-run — what guarantees one open run per delivery under simultaneous requests?
Escolha: partial unique index over active stops, plus the version of the delivery · Alternativas: check before writing (two requests both pass); only the version (holds while every writer raises it) · Degrau (C): 1
Base: ADR 11.2.0001 (partial unique index for one open record) · measured in `test_run_concurrency.py`
Verificado: parcial→corrigido — completeness by decision-reviewer, 2026-12-28: version per stop, lock of removed deliveries, run checked under the lock
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:E] map-link — which URL opens the stop in Google Maps without calling Google from the server?
Escolha: `https://www.google.com/maps/dir/?api=1&destination=<address>` · Alternativas: Directions API (needs a key and sends every address from the server); coordinates (need geocoding) · Degrau (C): —
Base: https://developers.google.com/maps/documentation/urls/get-started "You don't need a Google API key to use Maps URLs" · "URLs are limited to 2,048 characters for each request"
Verificado: parcial→corrigido — evidence-verifier, 2026-12-28: without `origin`, Maps uses the device location only if available and otherwise asks for it
Configuração candidata: another map provider per restaurant · Reversível: sim
```

## Alternatives considered

- `UnitOfWork` for the departure — rejected: the only one is private to `identity`, and one repository
  method covers the need with one transaction, as in `ordering` and `scheduling`.
- A new delivery for each attempt, as ADR 12.1.0001 said — rejected: the issue asks for the same
  delivery in another run, and retyping would duplicate the customer's data.
- Editing a run en route — rejected for now: the courier already left with a list.
- Do nothing (dispatch one by one) — rejected: there is no order and no trip to show the courier.

## Consequences

- **The address reaches Google when someone opens the link.** Name, phone, note and amount do not. A
  name typed inside the address goes along. The restaurant's privacy notice should mention it.
- A delivery failed without having been in a run loses the reason and time of that attempt when it is
  retried. Every reason may be retried, `cancelled` included.
- A retried delivery keeps `created_at`: it stays in the list of the day it was typed, and the 90-day
  term does not restart. One retried near the end of the term may lose its address while en route.
- A run belongs to the day it was created, so one still open after midnight is in yesterday's list.
- The migration creates no run for deliveries already en route; they end through their own routes.
- A wrong outcome still cannot be undone, and there is still no record of which account acted.

## References

- Issue #386; `docs/domain/delivery/own-deliveries.md` §4, §7 and §8.
- [ADR 12.1.0001](./12_1_0001-delivery-states-move-forward-under-a-version.md),
  [ADR 12.1.0002](./12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md),
  [ADR 11.2.0001](./11_2_0001-one-row-lock-per-table-and-service-and-a-partial-unique-index.md).
- Google. **Maps URLs — Get started**.
  <https://developers.google.com/maps/documentation/urls/get-started>. Read 2026-12-28.
