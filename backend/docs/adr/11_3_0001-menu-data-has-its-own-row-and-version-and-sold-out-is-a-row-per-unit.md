---
title: ADR 11.3.0001 — Menu data is one versioned row per product, apart from the registry, and sold out is a row per unit
description: Architecture Decision Record
when-use: Reference before adding a field to the menu, before letting price vary by unit, before changing what the menu shows or its order, before adding a field to the menu read of CatalogReadFacade, or before adding a version to the sold-out mark
keywords: [adr, catalog, menu, price, position, sold-out, optimistic-lock, facade, public-read]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 11.3.0001
decision: 'Price, description, position and on_menu live in menu_items, one row per product with its own version, replaced whole by PUT /menu/items/{product_id} over expected_version (0 = never written); sold out is a row in sold_out_products per tenant, unit and product, set idempotently without a version; one domain function decides what a menu shows (active, on the menu, priced) and serves both the staff route and CatalogReadFacade.read_unit_menu, whose types carry no internal field.'
context_stage: 11.3-digital-menu
bounded_context: catalog
---

# ADR 11.3.0001 — The shape of the menu

## Status

`accepted` — 2026-12-28 (Stage 11.3, issue #360). Closed by convention (records below). Showing the
sold-out product marked instead of hiding it is a product choice: the reversible option was applied
and the question is in the PR.

## Context

- `catalog` owns menu price, order and availability per unit (ADR 0.0.0034). Price per unit is out of
  the Stage (issue #360).
- The product registry is already edited whole under a version (ADR 9.1.0001), and the import from the
  PDV (Stage 10.5) will write it too.
- The issue requires a simultaneous edit of the menu to be refused, and a sold-out mark to affect one
  unit only.
- The facade menu is served to the end customer without login (Stage 11.4).

## Decision

1. **`menu_items`, at most one row per product**, with price, description, position, `on_menu` and a
   version of its own. A product nobody put on the menu has no row; it reads as the initial values at
   version 0, and the first write sends `expected_version: 0`. The write is one conditional statement,
   the form of ADR 4.8.0001 §2; a stale version gets 409 with both versions.
2. **Price is `NUMERIC(10,2)` and a string on the wire** (`"12.50"`), as the stock quantity. More than
   two decimals is refused, never rounded. Zero is a price; no price is `null`, and may be saved, but the
   product does not show.
3. **Order is a number per product** (0 to 9999, lower first, ties by name). A group has no order of its
   own because it is a free label (ADR 9.1.0001 §5): it takes the place of its first product.
4. **Sold out is the presence of a row** `(tenant, unit, product)`. The request says the wanted state,
   so repeating it changes nothing and there is no version: the last person to look at the kitchen is
   right. It stays until someone clears it.
5. **One domain function, `build_menu`, decides what shows.** Active, on the menu and priced; sold out
   shows marked. The staff route and the facade both use it.
6. **The facade menu has its own types** with product id, name, description, price and sold out. The
   contract test freezes the field names, so exposing another one is a decision.
7. **The foreign keys to `products` include the tenant**, inside the BC, so a row cannot point to the
   product of another restaurant.

```
[decision:C] menu-row — where do price, description and order live?
Escolha: own table with own version · Alternativas: columns in products under its version; one versioned document per restaurant · Degrau (C): 4
Base: ADR 9.1.0001 §3 (PUT /products replaces the whole record) · ADR 4.8.0001 §2 (conditional write, 0 = never written) · ADR 0.0.0034 (menu data owned by catalog)
Verificado: sustenta (evidence-verifier, 2026-12-28); limits below added after the decision-reviewer
Configuração candidata: price per unit, as rows that override this one · Reversível: sim (one-to-one with products)
```

```
[decision:C] sold-out-write — does the sold-out mark need a version?
Escolha: no, idempotent set of the wanted state per unit · Alternativas: version per mark; a list of sold-out products replaced whole · Degrau (C): 5
Base: issue #360 ("Marcar esgotado numa unidade não afeta as outras"; the conflict rule is about editing the menu; it does not speak of the mark)
Verificado: sustenta (evidence-verifier, 2026-12-28); the candidate below corrected after the decision-reviewer
Configuração candidata: clearing the marks every day, which needs the time of the mark and the day cutoff that scheduling owns · Reversível: sim
```

## Alternatives considered

- **Columns in `products`** — rejected: `PUT /products/{id}` would either erase the price or ask for it,
  and fixing a name would conflict with changing a price.
- **The whole menu as one versioned document** — rejected: two managers changing the price of different
  products would conflict.
- **Hide the sold-out product** — rejected: the staff could not find it to clear the mark. Who shows the
  menu to the customer can still hide it.
- **A second facade class only for the menu** — rejected for now: the types already keep the internal
  fields out.

## Consequences

- Reordering several products takes several writes, and each one can conflict on its own. A write for the
  whole order can be added if the screen needs it.
- Price, order and `on_menu` are the same in every unit.
- A product that leaves the menu keeps its sold-out marks, and they are there if it comes back. While it
  is out, no read shows them.
- The group is a free label under the version of the registry, and now the customer sees it: "Bebidas" and
  "bebidas" are two groups, and changing a group moves the product without a conflict here.
- With Eyemobile connected, its price wins (premise of the roadmap for Steps 9 to 13). Nothing here marks where
  a price came from; Stages 10.5 and 11.5 decide how the two meet.
- The menu read has no page: it loads every product with a menu row. The limits (position 9999, price
  99,999.99, description 500) are premises too; no menu was measured. Stage 11.4 adds the request limit.
- A price change does not record who made it or when.
- `CatalogReadFacade` now takes the menu repository too; its product reads did not change.
- Before accepting an order, Stage 11.4 has to read the menu again: the price or the mark may have changed
  since the customer opened the page.

## References

- Issue #360; [`docs/domain/catalog/menu.md`](../domain/catalog/menu.md).
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md),
  [ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md),
  [ADR 9.1.0001](./9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md).
