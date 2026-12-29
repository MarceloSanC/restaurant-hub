---
title: ADR 13.1.0001 — The subscription status is computed from stored dates, and a restaurant without a record is on a trial without an end
description: Architecture Decision Record
when-use: Reference before storing a subscription status, before adding a job that expires subscriptions, before treating a missing subscription as unpaid, or before changing the trial, grace period or billing day
keywords: [adr, billing, subscription, status, trial, overdue, suspended, cancelled, billing-day, timezone, configuration, price]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.1.0001
decision: 'A subscription stores only dates (trial end, last paid day, billing day, cancellation day) and its status is a pure function of them and of the current day in America/Sao_Paulo, so nothing has to run for it to expire; a restaurant with no stored record is on a trial without an end; price, trial length and grace period come from configuration.'
context_stage: 13.1-billing-domain
bounded_context: billing
---

# ADR 13.1.0001 — Subscription status from dates

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.1, issue #356). §1 is closed by convention. §3, §4 and §5 are
product choices: the reversible option was applied and is listed in the PR for the owner.

## Context

- The issue asks for five states (trial, active, overdue, suspended, cancelled) and requires that
  transitions by date do not depend on someone opening a screen.
- The project has no scheduler or worker, and no other Stage needs one yet.
- Every restaurant so far was created by the platform admin. None has a subscription, and none may
  lose access because of this delivery.
- `identity` cannot call `billing`: the edge is `billing` → `identity`, without cycles
  ([ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).

## Decision

1. **The status is never stored.** `Subscription.status(today)` derives it from `trial_ends_on`,
   `paid_through` and `cancelled_on`. Stored facts change only when someone acts.
2. **Dates, not instants, in `America/Sao_Paulo`.** Boleto, Pix and card fall due on a day. The unit
   timezone ([ADR 4.1.0005](./4_1_0005-unit-timezone-owned-by-identity.md)) is about shifts, and a
   restaurant may have units in more than one.
3. **No record means a trial without an end.** The repository returns that subscription instead of
   "not found". It covers the restaurants that already exist and the ones the admin creates later,
   without a data migration and without a hook in `identity`. The term starts with the first payment,
   or with the public sign-up (Stage 13.5), which stores a trial of the configured length.
4. **Overdue lasts the grace period, then suspended.** Both are only names here; Stage 13.4 decides
   what each one allows.
5. **A late payment continues the period; after suspension it restarts on the day it is recorded.**
   The billing day is stored, so 31 January is followed by 28 February and 31 March.
6. **Price, trial days and grace days are settings.** The price has no default: until it is set, the
   monthly amount is unknown and everything else works.

```
[decision:C] subscription-status — store the status or derive it?
Escolha: derive from dates · Alternativas: status column plus a daily job; status updated when read · Degrau (C): 1
Base: ADR 9.2.0001 §1 (one source for a derived value) · issue #356 (no dependency on a screen) · no scheduler in the repo
Verificado: não verificado (§4.2) — pure function in the domain, tested day by day
Configuração candidata: job that notifies on transition (13.4), reading the same function · Reversível: sim
```

## Alternatives considered

- Status column with a daily job — rejected: a job that fails leaves paid restaurants suspended or
  unpaid ones active, and the project would gain a scheduler for it.
- Backfill of a dated trial for existing restaurants — rejected: 14 days later all of them would be
  overdue, and Stage 13.4 would then cut their access.
- Do nothing — rejected: Stages 13.2 to 13.5 read this state.

## Consequences

- Listing by status is a computation over all restaurants, not an indexed query. Fine for the number
  of restaurants of a platform operator.
- **Declared limit:** a restaurant created by the admin never expires until its first payment is
  recorded. Stage 13.5 must store the trial, or a self-registered restaurant would not expire either.
- Changing the grace period changes the status of every subscription at once.
- There is no event of "became overdue". Stage 13.4 needs one if it sends an e-mail.

## References

- Issue #356; roadmap §"Steps 9 a 13 — escopo das Stages"; `docs/domain/billing/subscription.md`.
