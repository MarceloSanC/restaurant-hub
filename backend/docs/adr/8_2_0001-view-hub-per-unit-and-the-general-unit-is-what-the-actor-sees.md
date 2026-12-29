---
title: ADR 8.2.0001 — view_hub is granted per unit, and the General Unit is every unit the actor sees
description: Architecture Decision Record
when-use: Reference before giving another role access to the hub, before changing what the General Unit adds up, before exposing the units of an actor to another module, or before adding a panel route
keywords: [adr, hub, rbac, permission, general-unit, unidade-geral, visible-units, access-guard, facade, http]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 8.2.0001
decision: 'A new unit-scoped permission view_hub, held by owner and manager, opens the panels and joins GRANTABLE_WITHOUT_HOLDING; the General Unit is every unit the actor sees, each one authorized, and one refusal refuses the request; identity exposes those units through IdentityVisibleUnitsFacade, over the use case of GET /me; one route, GET /hub/overview, serves one unit or the General Unit and lists the units that entered.'
context_stage: 8.2-hub-http
bounded_context: hub
---

# ADR 8.2.0001 — Access to the hub, the General Unit and its route

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 8.2, issue #399). That the General Unit adds only what the person sees
is given by the issue. HR without access is a choice, listed in the PR for the owner.

## Context

- `docs/overview.md` gives the hub to directors and managers. HR already reads attendance and
  schedules in their own screens.
- Who sees which unit is a rule of `identity` (`User.can_view_unit`), already served by `GET /me`
  ([ADR 0.0.0026](./0_0_0026-a-login-reads-its-own-account-and-units-at-get-me.md)), whose use case
  had one driver: "a second one enters by decision".
- The SPA was written against `GET /hub/overview?unit_id=<id>|general`.

## Decision

1. **`view_hub`, per unit, for owner and manager.** It joins `GRANTABLE_WITHOUT_HOLDING`, so HR keeps
   creating managers. The guard port has the shape of the other modules.
2. **The General Unit is every unit the actor sees**: all of them for the owner, the memberships for a
   manager. It is not a unit and has no permission of its own.
3. **Each unit is authorized, one by one, and one refusal refuses the request.** Dropping it silently
   would present part of the sum as the whole. The answer lists the units that entered.
4. **With no unit at all**, the question goes to `identity` without a unit: the owner gets empty
   panels, everyone else 403.
5. **`IdentityVisibleUnitsFacade`** is the second driver of `GetMyAccountUseCase`. It accepts only an
   actor issued by `identity` ([ADR 0.0.0037](./0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md))
   and returns id, name and timezone. Seeing is not being allowed: the consumer still authorizes.
6. **One route, `GET /hub/overview`**, with `unit_id` in the query because its target may not be a
   unit. A unit of another restaurant and one that does not exist answer the same 403. Errors use the
   type `hub_error`.

## Alternatives considered

- General Unit only for the owner, as in the SPA preview — rejected: the issue says "the units the
  person can see", and a manager of two units has the same question.
- `view_hub` over the whole restaurant — rejected: it would show a manager the other units.
- Reusing `manage_attendance` — rejected: it would open the hub to HR as a side effect.
- The client sending the list of units — rejected: the server would have to check it anyway, and the
  client could forget one without anybody noticing.
- Do nothing (the SPA adds one call per unit) — rejected: the sum would live in the browser.

## Consequences

- A manager who loses a unit sees the General Unit shrink on the next request, and `units` says so.
- Every request reads the account and authorizes each unit twice (`view_hub`, and `manage_attendance`
  inside timeclock, [ADR 8.1.0001](./8_1_0001-the-hub-stores-nothing-and-reads-four-neighbours.md)).
- Opening the hub to HR later is one line in the role map.

## References

- Issue #399; `docs/domain/hub/panels.md`.
- [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 4.5.0001](./4_5_0001-scheduling-permissions-in-the-identity-role-map.md) (the exemption).
