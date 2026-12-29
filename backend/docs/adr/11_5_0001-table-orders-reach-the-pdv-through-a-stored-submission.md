---
title: ADR 11.5.0001 — A table order reaches the PDV through a stored submission sent by a command, and an unknown answer is never sent again by itself
description: Architecture Decision Record
when-use: Reference before sending anything to the PDV, before retrying a call whose answer was lost, before calling the network near an order, before turning the sending on for a restaurant, or before connecting another PDV to the table orders
keywords: [adr, ordering, pos, eyemobile, table-orders, till, outbox, retry, idempotency, backoff, system-actor, scheduled-command]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 11.5.0001
decision: 'The order and its submission to the PDV are written together, only when the unit is connected. The command send-table-orders, every minute, records the attempt, calls the PDV outside any transaction and records the answer. It repeats only what surely did not enter, with growing waits, for six hours. An answer lost after the request left becomes uncertain: it stops and a person checks the till. The team sees what is missing, why and what to do. The sending is off by default until the live validation.'
context_stage: 11.5-table-orders-to-pos
bounded_context: ordering
---

# ADR 11.5.0001 — How a table order reaches the PDV

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (Stage 11.5, issue #414). The issue asks for the retries, the visible failure and a PDV that
never stops a table. The switch of §7, the six hours, and who may settle (§5) are recommended options, reversible,
listed in the PR for the owner.

## Context

- **The public specification of Eyemobile 1.10.0 has a write route**: `POST /orders`, "Adiciona um pedido". It
  requires the event, the shop and a delivery type; an item takes our product code, price and quantity. So the first
  alternative of the issue applies. Nothing was sent to the API: this comes from reading the document.
- It has **no route to cancel or change an order**, and says nothing about idempotency or a unique
  `reference_key`. `GET /orders` takes only `limit` and `offset`, and returns the customer's data.
- A person at the table must be able to order, and the kitchen to work, with the PDV down.

## Decision

1. **The submission is born with the order**, in the same transaction (`till_submissions`, one row per order), and only
   if the unit is connected at that moment: sending enabled, keys saved, shop linked. That question reads our database.
   A restaurant without a PDV gets no row, no error and no pending item.
2. **Only `python -m restaurant_hub.cli send-table-orders` calls the PDV**, every minute. For each order: write
   `sending`, guarded by the version, so of two runs one takes it; call the PDV; write the answer. The network is
   between two transactions, never inside one, which is why the use case is in the allowlist of rule 10
   ([ADR 2.6.0002](./2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md) §3).
3. **It repeats only what surely did not enter**: no connection, failure while finding the event of the shop (a read, done
   before each order), 401, 403 and 429. It waits 1, 2, 4, 8, 16 and then 30 minutes, for six hours. 400, 404 and
   422 are refusals and stop at once.
4. **Any other end is `uncertain`, and it is never resent by itself**: timeout, cut connection, any 5xx, an unreadable
   200, or a process that died in the middle. A person looks at the till and either settles it or asks to send
   again. What this does not guarantee: a person who asks without looking may duplicate it.
5. **The team sees what is missing** in `GET /units/{unit_id}/till-orders`, with the reason and one task: type the order,
   type the items left out, check it, or remove it. Whoever operates ordering sees and settles it, and who did it is
   stored. An order that waits is taken off the queue (`hold`) **before** someone types it, or it could enter twice. One that
   nobody took five minutes after its time is shown too: the command may have stopped.
6. **An item whose product has no PDV code stays out and the rest goes.** Codes are read from `catalog` when
   sending and when showing. The customer's note and any customer data are not sent. **Cancelling** does not
   touch the submission: before leaving, the order is withdrawn; after, the list says to remove it at the till, because
   the API cannot.
7. **Off by default** (`POS_ORDER_SENDING_ENABLED`) until Stage 10.6 tries it with a real key: a wrong guess would put in a
   real till orders that only a person can undo. The guesses are P1 to P5 of `docs/domain/pos/daily-sales.md` §9, in one
   module.
8. **`pos` owns the PDV, `ordering` owns the submission.** The port `OrderIntake` names nothing of Eyemobile; another PDV
   is another adapter. `ordering` reaches it through `PosOrderFacade`, in a module of its own that
   `pos.application.facade` republishes. Listing the units with something due crosses restaurants without an actor, a
   registered exclusion as in
   [ADR 10.4.0001](./10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md) §2; sending
   runs as the system actor `table_order_sending`, with `operate_ordering`.

```
[decision:E] lost-answer-not-resent — may the command repeat an order whose answer was lost?
Escolha: no; uncertain, and a person decides · Alternativas: resend with the same reference_key; look it up in GET /orders first · Degrau (E): RFC
Base: RFC 9110 §9.2.2 "A client SHOULD NOT automatically retry a request with a non-idempotent method unless it has some means to know that the request semantics are actually idempotent, regardless of the method, or some means to detect that the original request was never applied." · Eyemobile API 1.10.0 gives neither means: `reference_key` is "referência externa do pedido", and nothing says it is unique
Verificado: parcial→corrigido (evidence-verifier, 2026-12-29: the quote is literal and is a SHOULD NOT with two exceptions; that a 503 leaves the doubt is our inference, since §15.6.4 speaks of retrying later and does not say that nothing was applied)
Configuração candidata: a lookup by reference_key, or an automatic resend if 10.6 shows that a repeated key is refused · Reversível: sim (one use case)
```

```
[decision:C] till-sending-outbox — who calls the PDV, and when?
Escolha: a row written with the order, sent by the scheduled command · Alternativas: call after commit in the request; a background task of the API process; a queue · Degrau (C): 1
Base: ADR 10.4.0001 (one entrypoint for what has no user) · ADR 13.3.0001 (the provider is called between two writes)
Verificado: não verificado (§4.2) — the base is this repository, read in this session
Configuração candidata: a worker that stays up, if a minute is too long for the till · Reversível: sim (the rows stay the same)
```

## Alternatives considered

- **Only the assisted list, without sending** (the second alternative of the issue) — not needed: the route exists. It is
  what a restaurant gets from any failure.
- **Send during the request, or right after the commit** — rejected: the customer would wait up to a minute for the PDV,
  and a process that dies after the commit would lose the order in silence.
- **Look for the order in `GET /orders` before asking a person** — postponed to 10.6: the answer carries
  `reference_key`, but there is no filter and no documented order, so not finding it proves little, and it reads the
  customers of the whole account.
- **Hold the whole order when one item has no code** — rejected by the issue: the rest goes on.
- Do nothing — rejected: every table order would be typed twice.

## Consequences

- The till gets the order up to a minute later, plus the queue. After the first failure of the PDV a unit
  stops for that run, so the other orders do not become uncertain too.
- Nothing is sent until the scheduler of Stage 6.2 runs the command. An order placed before the switch is turned on is not
  sent later.
- With the switch off again, or the shop unlinked, what waits becomes `not_connected`, is shown, and fails after six hours.
- The list reads all the submissions of the unit, which grow with its orders. Good for the pilot; later it needs a partial
  index or an archive.
- An order paid in the PDV may enter the daily sales twice, as an order and as a ticket: item E1 of the same document, §8.

## References

- Issue #414; roadmap Stage 11.5; `docs/domain/ordering/table-orders.md` §8; `docs/domain/pos/daily-sales.md` §9.
- [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 0.0.0037](./0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md),
  [ADR 10.2.0001](./10_2_0001-eyemobile-sales-are-read-by-shift-day-with-the-guesses-in-one-module.md),
  [ADR 13.3.0001](./13_3_0001-one-charge-per-period-issued-on-request.md).
- EYEMOBILE. **Eyemobile API**, version 1.10.0. https://docs.eyemobile.com.br/docs.json. Accessed: 29 Dec. 2026.
  SHA-256 `f409c722d81c92a07cfeb179b9bd034bd3694c9939a02703a70ceb6f345a1a87`.
- FIELDING, R.; NOTTINGHAM, M.; RESCHKE, J. **RFC 9110**: HTTP semantics. IETF, 2022. §9.2.2, §15.6.4.
