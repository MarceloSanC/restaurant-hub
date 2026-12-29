---
title: ADR 9.5.0001 — A recipe is replaced whole under a version, guarded by manage_products, and blocks the deletion of its ingredients
description: Architecture Decision Record
when-use: Reference before changing how a recipe is stored, edited or cleared, before giving another role access to recipes, before changing what blocks the deletion of an ingredient, or before writing the depletion of the day (Stage 9.6)
keywords: [adr, inventory, recipe, ingredient, product, optimistic-version, manage-products, catalog-read-facade, consumption]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.5.0001
decision: 'A recipe is addressed by its product, belongs to the restaurant and is replaced whole over expected_version (0 when there was none); an empty recipe is how one is cleared and counts as no recipe; quantities use the measure and scale of the ingredient; reading and writing require the existing tenant-wide manage_products; a restricting foreign key stops the deletion of an ingredient in a recipe, and the refusal lists the products; the consumption function never rounds.'
context_stage: 9.5-recipes
bounded_context: inventory
---

# ADR 9.5.0001 — Recipes of the sold products

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.5, issue #359). Who has access (owner and manager) is a product
question: the recommended option of the task was applied, it is reversible, and it is listed in the
PR for the owner.

## Context

- The recipe belongs to `inventory`, and the product id is an opaque column there (ADR 0.0.0034 §3).
  Products are never deleted, only deactivated (ADR 9.1.0001 §1).
- The issue asks for: whole replacement with an expected version, the active products without a
  recipe, a pure calculation for Stage 9.6, and no silent loss of an ingredient in use.
- Product and ingredient belong to the restaurant; only the balance belongs to a unit (ADR 9.2.0002).

## Decision

1. **`GET` and `PUT /products/{product_id}/recipe`, the whole recipe over `expected_version`**, in
   the form of ADR 4.8.0001 §1–2: a product that never had a recipe answers `version: 0` with no
   items, and a stale version gets 409 with both versions. The content is checked before the version:
   an old editor that still sends an ingredient deleted meanwhile gets 404 for the ingredient.
2. **An empty recipe is valid, and it is how a recipe is cleared.** The product returns to the
   pending list and the version keeps growing, so an old editor cannot write over it unseen. There is
   no `DELETE` route.
3. **Quantity is per portion sold, greater than zero, in the measure and scale of the ingredient**
   (ADR 9.2.0001 §3). The same ingredient twice is refused, because a sum and a mistake look the same.
4. **The product is read through `CatalogReadFacade`**, by a gateway in `adapters/out/catalog/`. A
   product of another restaurant answers like a missing one (404). An inactive product accepts a
   recipe, because its late sale still depletes the stock. The facade gains `list_active_products`,
   without pages, for `GET /products-without-recipe`.
5. **Access is `manage_products`**, which already is tenant-wide and held by owner and manager (ADR
   9.1.0002). The `AccessGuard` of `inventory` accepts it in `authorize_tenant`.
6. **An ingredient in a recipe is not deleted.** The foreign key is `RESTRICT`, so the check is
   atomic, as for the ledger. The refusal is 409 `ingredient_in_recipe`, with the products, inactive
   ones included. An ingredient that is in a recipe and has entries gets this refusal too, because
   the acceptance asks for the list whenever a recipe uses it.
7. **`consumption_of(sold, recipes)` never rounds.** A dish sold by weight can give more decimals than
   the measure accepts. "Refused, not rounded" (ADR 9.2.0001 §3) is about what a person types; this
   total is computed, and Stage 9.6 decides how to fit it to the scale, once per ingredient. A
   product sold without a recipe is returned as pending (ADR 0.0.0034 §2).

```
[decision:C] recipe-write — how is a recipe edited and cleared?
Escolha: PUT of the whole recipe over expected_version, 0 for "never written", empty items to clear · Alternativas: one route per item; DELETE route; no version · Degrau (C): 1
Base: issue #359 (gravar substitui a ficha inteira, com versão esperada) · ADR 4.8.0001 §1 and §2 (version 0, atomic check) · ADR 9.1.0001 §3 (whole record over expected_version)
Verificado: sustenta (evidence-verifier, 2026-12-28); precedence of the refusals added after the decision-reviewer
Configuração candidata: nenhuma · Reversível: sim (a DELETE route can be added later)
```

```
[decision:C] recipe-permission — which permission guards the recipe?
Escolha: the existing manage_products · Alternativas: new tenant-wide manage_recipes; manage_stock (unit-scoped); manage_tenant for writing (owner only) · Degrau (C): 1
Base: ADR 9.1.0002 §1 and §2 (one tenant-wide permission of owner and manager, no unit to narrow by) · ADR 3.4.0008 §1 (tenant-wide by explicit list)
Verificado: parcial→corrigido (evidence-verifier and decision-reviewer, 2026-12-28): ADR 3.4.0008 cited only for the explicit list; ADR 9.2.0002 confronted
Configuração candidata: manage_recipes, when a role needs one without the other · Reversível: sim (role map and one constant)
```

## Alternatives considered

- **New permission `manage_recipes`** — rejected for now: the same two roles would hold it, and it
  would need another named exemption so that `hr` keeps creating managers (ADR 9.1.0002 §3).
- **`manage_stock`** — rejected: it is given per unit, and the recipe has none.
- **Only the owner writes (`manage_tenant`)**, as for renaming an ingredient (ADR 9.2.0002 §2) —
  rejected for now: the task recommends owner and manager, who already edit the product together.
  It is the answer if the owner does not want a manager to change what other units deplete.
- **Previous check before deleting an ingredient** — rejected: a recipe saved in between would lose
  the item, or the delete would fail with an error that says nothing.
- **Remove the ingredient from the recipes with it** — rejected: it is the silent loss the issue forbids.
- **Do nothing** — rejected: Stage 9.6 has no other source for what a sale consumes.

## Consequences

- A manager of one unit edits the recipe used by all of them, as with the product (ADR 9.1.0002 §2).
  From Stage 9.6 on, that changes what the sale depletes in units where the manager has no access.
- `hr` creates manager accounts, so the provisional exemption of ADR 9.1.0002 §3 now reaches recipes.
- Ingredients are listed only by `GET /units/{unit_id}/stock`, under `manage_stock`: the recipe
  screen picks one unit of the user to list them, and a manager without units cannot.
- The refusal of item 6 shows product names under `manage_stock`. The two permissions have the same
  holders today; whoever separates them has to look at it. If the recipe is emptied between the
  refusal and the reading of the products, the list comes empty and a new attempt succeeds.
- The list without pages assumes a small catalog; none was measured (ADR 9.1.0001 §6).
- A product that consumes nothing from the stock stays in the pending list; there is no way to mark
  it as "needs no recipe".
- The smallest quantity is the scale of the measure: one gram in kg (0.001) or in g; half a
  gram is refused. Widening a scale is safe (ADR 9.2.0001 §3).
- There is no history of recipes: redoing an old day (Stage 9.6) uses the recipe of now.
- `inventory` now has two facade edges, as ADR 0.0.0034 foresaw.

## References

- Issue #359; [`docs/domain/inventory/recipes.md`](../domain/inventory/recipes.md).
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 4.4.0004](./4_4_0004-staff-read-facade-and-scheduling-gateway-edge.md),
  [ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md),
  [ADR 9.1.0001](./9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md),
  [ADR 9.1.0002](./9_1_0002-manage-products-for-owner-and-manager.md),
  [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md),
  [ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md).
