---
title: ADR 11.3.0002 — Price and order stay under manage_products; a new unit-scoped operate_menu, held by every restaurant role, covers the unit menu and the sold-out mark
description: Architecture Decision Record
when-use: Reference before letting another role edit prices, before splitting reading the unit menu from marking sold out, or before giving price a unit and so a unit-scoped permission
keywords: [adr, catalog, menu, permission, rbac, unit-scope, employee, sold-out, operate-menu]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 11.3.0002
decision: 'Editing and listing menu data requires manage_products (owner and manager, tenant-wide); reading the menu of a unit and marking a product sold out in it require the new unit-scoped operate_menu, held by owner, manager, hr and employee, so it needs no entry in GRANTABLE_WITHOUT_HOLDING; platform_admin holds neither.'
context_stage: 11.3-digital-menu
bounded_context: catalog
---

# ADR 11.3.0002 — Who does what on the menu

## Status

`accepted` — 2026-12-28 (Stage 11.3, issue #360). Who may do what is given by the issue ("Dono e
gerente editam preço e ordem; qualquer login da unidade marca esgotado nela"); this ADR decides which
permissions say it.

## Context

- Price, description and order belong to the restaurant, not to a unit (ADR 11.3.0001). ADR 9.1.0002 §2
  left the permission of the menu to this Stage.
- The premises of Steps 9 to 13 in `roadmap.md` say that HR has no access to these modules. The issue,
  written later and for this Stage, says any login of the unit, and it prevails for the unit menu only.
- The sold-out mark belongs to a unit. Whoever sees the dish run out is often an employee.
- An account is created only by someone who holds every permission of its role (ADR 2.4.0003 §2), except
  the ones in `GRANTABLE_WITHOUT_HOLDING`.

## Decision

1. **Menu data uses `manage_products`.** Same holders and same target as the registry; a second
   permission would be a synonym. A manager of one unit therefore changes the price in all of them, the
   reach ADR 9.1.0002 §2 already gave. Renaming an ingredient went to the owner alone (ADR 9.2.0002 §2);
   here the issue names the manager.
2. **`operate_menu`, unit-scoped, for every restaurant role.** It covers reading the menu of the unit and
   marking sold out in it. Owner reaches every unit; the others, the units they are members of. A unit of
   another restaurant and one that does not exist get the same 403.
3. **It does not enter `GRANTABLE_WITHOUT_HOLDING`.** All four roles hold it, so nobody loses the
   creation of an account.
4. The catalog `AccessGuard` gains `authorize`, for a unit, beside `authorize_tenant` (law L-CG6), the
   form of the inventory port. Route and use case both authorize (ADR 0.0.0020).

```
[decision:C] menu-permissions — which permissions express the two audiences of the issue?
Escolha: manage_products for menu data; new unit-scoped operate_menu for all roles · Alternativas: new manage_menu for owner and manager; reuse view_own_schedule, which every role holds; one permission for reading and another for marking · Degrau (C): 1
Base: issue #360 (audiences) · ADR 3.4.0008 §1 (a permission is tenant-wide or unit-scoped by its target) · ADR 9.1.0002 §1 (the pair read/edit is one permission when the holders are the same)
Verificado: parcial→corrigido (evidence-verifier and decision-reviewer, 2026-12-28): basis of ADR 9.1.0002 narrowed, HR premise and limits added
Configuração candidata: taking operate_menu from hr, which also needs the exemption of §3, or hr stops creating employees · Reversível: sim (code only, nothing persisted)
```

## Alternatives considered

- **`manage_menu` for owner and manager** — rejected: same holders as `manage_products`, and it would need
  the HR exemption again.
- **Any login, with no permission** — rejected: every use case authorizes a named permission (ADR
  0.0.0020), and `platform_admin` would pass.

## Consequences

- `employee` can now change something in the restaurant, for the first time: one reversible mark, in its
  own unit. There is no record of who marked it.
- Someone terminated in `staff` whose account is still active keeps the unit and can still mark. The
  cut is to deactivate the account (ADR 0.0.0036), a separate act.
- `hr` can set up a manager account, which now also edits prices. The exemption that allows it is still
  provisional (ADR 9.1.0002 §3).
- If price gets a unit, editing it needs a unit-scoped permission, and that one meets the HR rule of
  ADR 9.2.0002.

## References

- Issue #360; [`tenancy-and-access.md`](../domain/identity/tenancy-and-access.md) §3.2.
- [ADR 9.1.0002](./9_1_0002-manage-products-for-owner-and-manager.md),
  [ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md),
  [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md),
  [ADR 2.4.0003](./2_4_0003-authorization-composition-at-boundary.md).
