---
title: ADR 13.2.0001 — The owner reads the subscription, the platform administrator lists and marks payments, and billing reads restaurants through the identity facade
description: Architecture Decision Record
when-use: Reference before letting another role see the subscription, before adding a platform route in a bounded context other than identity, before reading restaurants or units from billing, or before backfilling subscriptions
keywords: [adr, billing, http, access, manage_tenant, manage_platform, impersonation, facade, restaurant-directory, put, backfill]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.2.0001
decision: 'GET /subscription asks for manage_tenant, so only the owner reads it; GET /platform/subscriptions and PUT /platform/subscriptions/{tenant_id}/payments/{period_starts_on} ask for manage_platform, which an administrator acting as owner does not hold; billing reads restaurant names and unit counts through IdentityRestaurantFacade; the migration writes no row for existing restaurants.'
context_stage: 13.2-billing-http
bounded_context: billing
---

# ADR 13.2.0001 — Access and restaurants in billing

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.2, issue #356). Closed by convention (record below).

## Context

- The owner sees the subscription; the platform administrator lists all of them and marks payments
  received outside the provider (issue #356).
- `manage_tenant` is held by the owner only, and `manage_platform` by the platform administrator only.
- An administrator can enter a restaurant as its owner
  ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).
- The price is per unit, and restaurants and units belong to identity
  ([ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).

## Decision

1. **`GET /subscription` asks for `manage_tenant`.** No new permission: the one that already means
   "the restaurant as a whole, owner only" covers it. The restaurant comes from the token
   ([ADR 0.0.0005](./0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md)).
2. **The `/platform/subscriptions` routes ask for `manage_platform`**, with neither tenant nor unit
   as target: the restaurant in the path is the resource. An administrator acting as owner is an
   owner there: sees that subscription, and gets 403 on the platform routes.
3. **Marking a payment is `PUT .../payments/{period_starts_on}`.** The period is the identity of the
   payment (ADR 13.1.0002), so it is in the path, and repeating the request is safe by definition of
   the method. The answer is the subscription, always 200. A period that is not the next one is 409
   with `expected_period_starts_on`.
4. **Billing reads restaurants through `IdentityRestaurantFacade`** (id, name, number of units), a
   facade-only read of identity. It does not authorize; the three use cases of billing do, before
   reading. It counts units with one read per restaurant, as `GET /platform/restaurants` does.
5. **The migration creates no rows.** A restaurant without a row is in a trial with no end
   (ADR 13.1.0001), so nobody loses access and restaurant creation in identity does not call billing.
6. **Price, trial days and grace days are settings.** The price has no default and appears in no
   file; until it is set, the amounts are `null`. An impossible value stops the boot.

```
[decision:C] billing-access — which permission opens the subscription, and who marks payments?
Escolha: manage_tenant and manage_platform · Alternativas: new view_billing permission; let the manager read · Degrau (C): 1
Base: issue #356 · ADR 0.0.0005 · ADR 0.0.0029 · ADR 0.0.0034
Verificado: não verificado (§4.2) — the base is this repository, read in this session
Configuração candidata: a billing permission granted to the manager · Reversível: sim
```

## Alternatives considered

- A `view_billing` permission — rejected for now: its only holder would be the owner, who already has
  `manage_tenant`. It is the change to make if the manager should see the subscription.
- `POST /payments` with the period in the body — rejected: it creates nothing the second time.
- A copy of the restaurant name and unit count in billing — rejected: a second owner of the data.
- Do nothing (administrator edits the database) — rejected: no record of who marked it, and no
  protection against marking twice.

## Consequences

- The list reads the database once per restaurant. Fine for dozens; a count query in identity is the
  answer when it is not.
- Nothing is blocked. Stage 13.4 reads the state through `BillingReadFacade`.
- No route starts a trial with an end, cancels, or undoes a payment. The first belongs to Stage 13.5;
  the other two wait for the owner's decision.

## References

- Issue #356; `docs/domain/billing/subscription.md` §6; [ADR 13.1.0002](./13_1_0002-a-payment-is-identified-by-the-period-it-pays.md).
