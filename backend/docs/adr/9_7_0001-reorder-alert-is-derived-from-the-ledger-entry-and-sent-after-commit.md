---
title: ADR 9.7.0001 — The reorder alert is derived from the ledger entry, raised at the single write door of the ledger and sent after commit to the people who asked for it
description: Architecture Decision Record
when-use: Reference before writing a new kind of stock entry or a new repository that appends to the ledger, before changing when the reorder e-mail is sent, before changing who receives it, or before adding another alert of inventory
keywords: [adr, inventory, reorder-point, replenishment, alert, email, crossing, ledger-writer, after-commit, recipients, identity-audience-facade]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.7.0001
decision: 'A crossing is the balance going from above the reorder point to it or below it within one write, computed from the entries themselves with no "already notified" state; every write to stock_entries goes through LedgerWriter, which calls a required listener once after commit; the listener never raises; each person turns on their own alert per unit, and identity filters the recipients at sending time to active accounts that still hold manage_stock there.'
context_stage: 9.7-replenishment-alerts
bounded_context: inventory
---

# ADR 9.7.0001 — Reorder point and its e-mail

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.7, issue #384). Who receives the e-mail (§4) is a product question:
the recommended option was applied, it is reversible, and it is listed in the PR for the owner.

## Context

- The issue asks for one e-mail per crossing, valid again after restocking; for every kind of entry,
  future ones included; and a failure to send must not undo or block the entry.
- Each entry carries `delta` and `balance_after`, and the entries of one book are serialized
  (ADR 9.2.0001). Six use cases write entries today, through two repositories; Stage 9.6 adds more.
- `EmailSender` already exists in `shared/`, and scheduling already sends after commit, absorbing the
  failure (ADR 4.6.0001). Real sending is issue #171.
- `inventory` stores no account data. E-mail, role and units belong to `identity` (ADR 0.0.0034).

## Decision

1. **The point is a setting of (unit, ingredient)**, in the measure and scale of the ingredient, zero
   or more. No point, no alert. Zero means "tell me when it runs out". It has no history and no
   version: the last write wins, and it goes away with the ingredient.
2. **A crossing is a balance above the point before the write and at or below it after.** `before` is
   `balance_after - delta` of the first entry of the book in the write, `after` is the `balance_after`
   of the last. Nothing records that an alert was sent: a second loss below the point starts from
   below, and going above the point again re-arms the alert. The result is **net per write**: redoing
   a day of sales reverses and records again in one transaction, and the balance in between was never
   anybody's balance. Setting a point sends nothing; the list already shows what is below it.
3. **There is one door to write the ledger.** `LedgerWriter.transaction()` is the only code that
   inserts into `stock_entries`, and it calls the `OnRecorded` listener once, after commit (law
   L-SE7). The listener is a required constructor argument of every repository that appends. Two
   tests guard it: one refuses any other module of the project that writes to the table; the other
   runs a scenario for every member of `EntryKind`, on the fake and on Postgres, and fails for a kind
   without one. The listener never raises, and logs the failure without address or message.
4. **Each person turns on their own alert, per unit**, with `manage_stock` there; it starts off. At
   sending time `IdentityAudienceFacade.unit_audience` returns, among those accounts, the active ones
   that still hold the permission on the unit, with the current e-mail. One message per person per
   write, listing every ingredient that crossed. The facade does not authorize (ADR 3.5.0001 §1), so
   it only answers about account ids the caller already has.
5. **Access is `manage_stock` on the unit** (ADR 9.2.0002) for the point, the list and the switch.

```
[decision:C] crossing-source — where does "crossed" come from?
Escolha: the entries of the write · Alternativas: a "notified" flag per point; a periodic job comparing balances · Degrau (C): 1
Base: issue #384 (um e-mail por cruzamento; todo tipo de movimento) · ADR 9.2.0001 (balance_after on every line, one writer per book) · ADR 4.6.0001 (send after commit, absorb the failure)
Verificado: não verificado (§4.2)
Configuração candidata: nenhuma · Reversível: sim (nothing persisted)
```

## Alternatives considered

- **Each use case calls the notifier** — rejected: a new kind of entry would be silent until somebody
  remembered, which is what the issue forbids.
- **Database trigger** — rejected: it runs inside the transaction and cannot reach the e-mail port.
- **"Already notified" flag** — rejected: a second state to keep in step with the balance, and it has
  to be cleared by every write that restocks.
- **One switch per unit that mails every owner and manager** — viable, and the alternative to §4 if
  the owner wants the restaurant, not the person, to decide. Rejected for now: it mails people who
  did not ask, and with several units the owner gets all of them. It would replace the subscription
  table by one row per unit and ask identity for everybody who holds the permission.
- **Outbox with retry** — rejected for now: the list of `GET /units/{unit_id}/reorder-points` is the
  source of truth, and a lost e-mail loses no data. To be reopened with issue #171.
- **Do nothing** — rejected: the screen only helps whoever opens it.

## Consequences

- A lost e-mail is not sent again until the next crossing. If the process dies between commit and
  sending, nothing is logged either.
- Sending happens inside the request, as in ADR 4.6.0001: a slow provider delays the answer.
- A balance that hovers around the point sends one e-mail per crossing; there is no minimum interval.
- A count that finds less than the point sends the e-mail, even when the goods were gone long before.
- The platform admin who entered the restaurant as owner can turn the switch on, but receives
  nothing: the account belongs to no restaurant.
- Whoever loses access to the unit stops receiving at once; the subscription row stays, and is valid
  again if the access comes back.
- A repository that writes `reverse` and `record` in **two** transactions can send an e-mail for the
  second one. Redoing a day must be one transaction (§2).
- `inventory` has a third facade edge, the second with identity.

## References

- Issue #384; [`docs/domain/inventory/replenishment.md`](../domain/inventory/replenishment.md).
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 3.5.0001](./3_5_0001-cross-bc-facade-and-gateway-edge.md),
  [ADR 4.6.0001](./4_6_0001-publication-emails-the-affected-staff-after-commit-when-the-restaurant-opts-in.md),
  [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md),
  [ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md).
