---
title: ADR 10.1.0003 — One unit-scoped permission, manage_sales, covers seeing the revenue and importing the sales
description: Architecture Decision Record
when-use: Reference before showing revenue in another screen, before splitting seeing and importing sales, or before giving another role access to revenue
keywords: [adr, pos, sales, revenue, rbac, permission, access-guard, manager, hr, grantable-without-holding]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.1.0003
decision: 'Identity gains manage_sales, unit-scoped, held by owner and manager, required to see the revenue and to import the sales of a unit; hr, employee and platform_admin do not hold it; it joins GRANTABLE_WITHOUT_HOLDING so that hr keeps creating managers.'
context_stage: 10.1-daily-sales-import
bounded_context: pos
---

# ADR 10.1.0003 — Who sees the revenue

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.1, issue #353). Who sees the revenue (owner; manager in their units)
is given by the issue, and the roadmap still lists it as the default until the owner answers. That the
same people import, and the exemption of §2, are recommended options, listed in the PR for the owner.

## Context

- The issue names one permission, "ver faturamento", and does not say who sends the file.
- Whoever sends the file has already seen its numbers.
- `pos` needs its own `AccessGuard`, like the other BCs
  ([ADR 0.0.0016](./0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)).

## Decision

1. **`manage_sales`, per unit, for owner and manager**, covers both operations, as `manage_stock` does
   ([ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md)). Every
   use case authorizes its own target first
   ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)), and so does the
   route.
2. **It joins `GRANTABLE_WITHOUT_HOLDING`**, for the reason of ADR 9.2.0002 §3: otherwise HR would stop
   creating managers (issue #269). The owner's decision of 2026-12-02 covers `manage_schedule` only, so
   this is provisional, as in [ADR 9.1.0002](./9_1_0002-manage-products-for-owner-and-manager.md).
3. The platform admin sees the revenue only when acting as owner
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).

```
[decision:C] sales-permission — one permission or two for seeing and importing?
Escolha: one, manage_sales · Alternativas: view_revenue + import_sales; reuse manage_stock · Degrau (C): 1
Base: ADR 9.2.0002 §2 and §Alternatives ("Split when a role needs only to read") · ADR 3.4.0008 (unit-scoped when the target is a unit) · issue #353 (audience)
Verificado: parcial→corrigido (2026-12-28, evidence-verifier: quote of ADR 9.2.0002 made literal; decision-reviewer: the exemption is provisional, §2)
Configuração candidata: import without seeing, if someone else sends the file · Reversível: sim (role map in code)
```

## Alternatives considered

- **Two permissions** — rejected for now: the same roles would hold both.
- **Reuse `manage_stock`** — rejected: revenue and stock are different modules, which a restaurant may
  not both use.
- Do nothing — rejected: revenue is the most sensitive number of the restaurant; it needs a named permission.

## Consequences

- HR can create a manager with a password HR chooses, log in with it and see the revenue. It is the same kind of risk
  the owner accepted for schedules (note of ADR 4.5.0001), and still has to confirm for revenue.
- The hub (Step 8) asks for `manage_sales` to show revenue.

## References

- Issue #353, issue #269; [`tenancy-and-access.md`](../domain/identity/tenancy-and-access.md) §3.4.
- [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md),
  [ADR 4.5.0001](./4_5_0001-scheduling-permissions-in-the-identity-role-map.md).
