---
title: ADR 9.2.0002 — One unit-scoped permission covers the stock of a unit, and renaming an ingredient is the owner's
description: Architecture Decision Record
when-use: Reference before giving another role access to stock, before splitting manage_stock into view and write, before adding a restaurant-wide stock operation, or when a manager gains a permission HR does not hold
keywords: [adr, inventory, stock, rbac, permission, access-guard, manager, hr, grantable-without-holding]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.2.0002
decision: 'A new unit-scoped permission manage_stock, held by owner and manager, covers viewing, recording, counting, creating an ingredient and deleting one without entries; renaming an ingredient changes every unit and requires manage_tenant (owner); HR, employee and platform_admin have no access; manage_stock joins GRANTABLE_WITHOUT_HOLDING so that HR keeps creating managers.'
context_stage: 9.2-inventory-ledger
bounded_context: inventory
---

# ADR 9.2.0002 — Who does what in stock

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.2, issue #341). The audience (owner and manager in their units, no
HR, no employee, platform admin only when acting as owner) is given by the Stage. §2 is the product
part, applied as the recommended option and listed in the PR for the owner.

## Context

- The balance belongs to a unit, but the ingredient belongs to the restaurant: the same name shows in
  every unit.
- A manager is a member of some units. [ADR 0.0.0023](./0_0_0023-rename-and-delete-job-function-need-reach-over-its-units.md) already decided the same shape for job
  functions: whoever changes something shared needs reach over everything it touches.
- An account can only be created by someone who holds every permission of its role. HR creates
  managers by a sponsor decision (issue #269), and lost that once when managers gained a permission
  HR did not hold; the exemption `GRANTABLE_WITHOUT_HOLDING` was the fix
  ([ADR 4.5.0001](./4_5_0001-scheduling-permissions-in-the-identity-role-map.md)).

## Decision

1. **Inventory has its own `AccessGuard` port** and a local adapter over the identity access facade,
   like staff and scheduling ([ADR 4.5.0003](./4_5_0003-scheduling-http-edge-shape.md)). Every use case authorizes its own target first
   ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md)), and so does the route.
2. **`manage_stock`, per unit, for owner and manager.** It covers reading and writing: no role needs
   to see the stock without recording it. It also covers creating an ingredient and deleting one that
   has no entry in any unit, because both leave every other unit's data as it was. **Renaming** changes
   what every unit sees, so it requires `manage_tenant`, which only the owner holds.
   > **Note (2026-12-28, Stage 9.5, issue #359):** an ingredient used in a recipe is not deleted
   > either, even without entries ([ADR 9.5.0001](./9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md) §6).
3. **`manage_stock` joins `GRANTABLE_WITHOUT_HOLDING`.** Without it, HR would lose the creation of
   managers again. The exemption holds only unit-scoped permissions, which is why no restaurant-wide
   stock permission was created for the manager.
4. The platform admin holds nothing here. Acting as owner, it has the owner's access
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).

```
[decision:C] stock-rename — who renames an ingredient, which every unit shares?
Escolha: owner, through manage_tenant · Alternativas: any manager (one unit renames for all); a new restaurant-wide permission for owner and manager (cannot join the HR exemption, §3) · Degrau (C): 1
Base: ADR 0.0.0023 (rename needs reach over all units) · ADR 3.4.0008 (a permission is either tenant-wide or unit-scoped)
Verificado: não verificado (§4.2) — role map in code, nothing persisted
Configuração candidata: allow the manager who is a member of every unit · Reversível: sim
```

## Alternatives considered

- `view_stock` and `manage_stock` — rejected for now: the two sets of roles would be equal. Split when
  a role needs only to read.
- Giving `manage_stock` to HR — rejected: the Stage says HR has no access to stock.
- Do nothing (reuse `manage_unit` or another existing permission) — rejected: it would tie stock to a
  permission that means something else.

## Consequences

- A manager who mistypes an ingredient name fixes it by deleting it before the first entry, or asks
  the owner.
- HR can create an account with an access HR does not have; that is the risk already accepted in the
  note of ADR 4.5.0001, now with stock too.
- **Any new permission given only to owner and manager meets the same HR rule**, including the ones of
  the other new modules.

## References

- Issue #341, issue #269; `docs/domain/inventory/stock-ledger.md`.
- [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md).

## Supersessão parcial

**2026-12-28 — "both leave every other unit's data as it was" (§2) superada em parte pelo
[ADR 9.4.0002](./9_4_0002-supplier-item-link-belongs-to-the-unit.md) §4.** Apagar o insumo apaga
também as ligações dele com itens de fornecedor, em toda unidade; o estoque de nenhuma muda.
