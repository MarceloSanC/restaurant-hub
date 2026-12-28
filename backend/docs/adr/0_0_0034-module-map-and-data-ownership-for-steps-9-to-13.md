---
title: ADR 0.0.0034 — Six bounded contexts for Steps 9 to 13, with one owner per shared datum and one-way facade edges
description: Architecture Decision Record
when-use: Reference before creating catalog, inventory, pos, ordering, delivery or billing, before adding a facade edge between them, or when unsure which module owns product, price, recipe, sale or PDV credential
keywords: [adr, bounded-context, catalog, inventory, pos, ordering, delivery, billing, facade, data-ownership, issue-330]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: "0.0.0034"
decision: 'Steps 9 to 13 add six bounded contexts: `catalog` owns the sold product and its menu data, `inventory` owns ingredient, recipe and stock movement, `pos` owns everything that comes from or goes to the point-of-sale system (sales, credentials, order push), `ordering` owns table and order, `delivery` owns courier and delivery, `billing` owns plan and subscription; they read each other only through application facades, and the edges form no cycle.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0034 — Module map and data ownership for the backlog modules

## Status

`accepted` — closed by convention (record below). The business scope of each module is not decided
here: it is in `roadmap.md` §"Steps 9 a 13 — escopo das Stages", with the open questions in issue
#330.

## Context

- Steps 9 to 13 (stock, Eyemobile, table orders, delivery, billing) were a backlog without Stages.
  Three of them need the same product: the recipe consumes ingredients per product, the menu sells
  it, the till reports it sold.
- Bounded contexts are independent and cross only through `application/facade.py` and a gateway
  (ADR 3.5.0001), without foreign keys between them (ADR 3.3.0002).
- The Eyemobile public API serves sold items, products, menus and orders, and accepts new orders,
  under one pair of keys per client (`https://docs.eyemobile.com.br/docs.json`, version 1.10.0).
  Three modules would otherwise need the same credential.

## Decision

| BC | Owns | Reads through a facade |
|---|---|---|
| `catalog` | sold product, its code in the PDV, menu price, order and availability per unit | `pos` (products to import) |
| `inventory` | ingredient, recipe, stock movement and balance, reorder point, supplier item mapping | `catalog` (product), `pos` (quantity sold per day) |
| `pos` | daily sales, PDV credential, shop ↔ unit link, order push | none |
| `ordering` | table, table service, order, kitchen status | `catalog` (menu), `pos` (order push) |
| `delivery` | courier, delivery, run | `pos` (delivery orders) |
| `billing` | plan, subscription, payment notice | `identity` (provision restaurant and owner) |

1. **Every one of them** also consumes the `identity` access facade for authorization, as `staff`
   and `scheduling` do (ADR 0.0.0016, ADR 0.0.0020).
2. **`pos` speaks product codes, not catalog ids.** It reports what was sold by the code the PDV
   uses; `catalog` holds that code on its product; `inventory` joins the two. A code without a
   product, or a product without a recipe, is listed as pending instead of failing the day.
3. **The recipe belongs to `inventory`.** Its only v1 use is to turn a sale into consumption. The
   product id is an opaque column there.
4. **An order copies name and price** from the menu when it is placed. A later menu change does not
   rewrite it.
5. **The vendor adapter lives in `pos`**, behind a port. `ordering` and `delivery` never see
   Eyemobile; another PDV is another adapter.
6. The BC names are declared in the roadmap list, so ADRs can use them. The package of each BC and
   its named edges in `.importlinter` are created by the Stage that needs them.

```
[decision:C] module-map — how do Steps 9 to 13 split, and who owns the shared product?
Escolha: six BCs with one owner per datum · Alternativas: one "operations" BC; product inside inventory; one PDV client per module · Degrau (C): 1
Base: LAYOUT.md §3 and ADR 3.5.0001 (independent BCs, facade and gateway) · ROADMAP-1 "um BC por módulo/preocupação" · Eyemobile API 1.10.0 (one key pair for sales, menus and orders)
Verificado: não verificado (§4.2) — boundary map; no port, schema, HTTP contract or tenant rule is fixed here, each comes with its Stage
Configuração candidata: another PDV as a second adapter of pos · Reversível: sim (no code yet)
```

## Alternatives considered

- Product inside `inventory` — rejected: a restaurant that uses only table orders would depend on
  the stock module to have a menu.
- Product inside `pos`, mirrored from the till — rejected: without Eyemobile there would be no
  product at all, and the file import (Stage 10.1) has no registry behind it.
- One client of the PDV per module — rejected: three copies of the credential.
- Do nothing — rejected: each parallel session would choose its own owner for the product.

## Consequences

- Eight Stages can start at once, because the first Stage of each BC needs no other new BC.
- `inventory` has two facade edges, the most of the new modules; a change in either facade reaches it.
- Shared files (composition root, role map, `.importlinter`, migrations) still conflict between
  parallel sessions; the roadmap lists them.
- With Eyemobile connected the restaurant keeps products in two places. Stage 10.5 imports them;
  keeping both in step automatically is not in v1.

## References

- Issue #330; `roadmap.md` §"Steps 9 a 13 — escopo das Stages".
- [ADR 3.5.0001](./3_5_0001-cross-bc-facade-and-gateway-edge.md),
  [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md),
  [ADR 0.0.0016](./0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md),
  [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md).
- EYEMOBILE. **Eyemobile API**, version 1.10.0. Available at: https://docs.eyemobile.com.br.
  Accessed: 28 Dec. 2026.
