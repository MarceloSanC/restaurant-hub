---
title: ADR 10.5.0001 — PDV products are previewed, then created or linked by a person, and never overwrite the catalog
description: Architecture Decision Record
when-use: Reference before changing how products come from the PDV into catalog, before letting an import edit an existing product, or when choosing who may import
keywords: [adr, catalog, pos, import, eyemobile, pos-code, preview, facade, manage-products]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.5.0001
decision: 'catalog reads the PDV product list through a new pos facade, shows it compared with its own products, and on confirmation creates the chosen ones or sets the code of a product that has none, in one transaction; a code or product already taken is reported and left as it is; whoever has manage_products may import.'
context_stage: 10.5-catalog-import-from-pos
bounded_context: catalog
---

# ADR 10.5.0001 — How PDV products enter the catalog

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.5, issue #400). Preview and confirmation, not overwriting and pointing out the taken
code come from the issue. §5 is a recommended option, reversible, listed in the PR for the owner.

## Context

- A sale finds its product by the PDV code ([ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)
  §2). Typing every code by hand is slow and a typo leaves the product without stock depletion.
- The restaurant may already have registered products, without the code and with its own names and groups.
- `catalog` owns the product; `pos` owns the PDV keys and never lets them out.

## Decision

1. **`catalog` asks, `pos` answers.** `PosProductFacade` returns code, name and active, read live. One new pair in
   `bc-independence`: `catalog.adapters.out.pos` → `pos.application.facade`. Nothing of the PDV list is stored.
2. **The preview writes nothing.** Each PDV product is `new`, `linked` (some product, active or not, has the code) or
   `invalid` (code or name that the domain refuses). For the unlinked ones it suggests products **without a code** and with the same name,
   ignoring case and spacing. It is a suggestion: names repeat ([ADR 9.1.0001](./9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md)).
3. **The confirmation says what to do with each code**: create, with the name and group the person checked, or link to
   a product. Linking writes the code and the version, nothing else. It does not ask the PDV again: whoever confirms
   can already register any code by hand.
4. **What does not fit is left out and reported**, and the rest is written, in one transaction: code already taken,
   product that already has a code, unknown product, product edited meanwhile. The unique code (L-PR3) decides, so
   repeating the request or two people confirming at once duplicates nothing. A malformed request (repeated code,
   invalid name, more than 1000 items) is refused whole.
5. **Permission: `manage_products`**, owner and manager
   ([ADR 9.1.0002](./9_1_0002-manage-products-for-owner-and-manager.md)). The import creates products, which the manager already does.
   Using the connection is not managing it, as with the manual sync
   ([ADR 10.3.0002](./10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md)); `manage_pos_connection`
   stays with the owner.
6. **A PDV failure is not a client error**: 409 when the restaurant has to connect or save the keys again, 503 when it is worth
   trying later, 502 when the answer makes no sense.

## Alternatives considered

- **Import everything automatically, or together with the sales sync** — rejected: the issue asks for confirmation, and the PDV list
  has items the restaurant does not want in its catalog.
- **Link by equal name without asking** — rejected: a wrong pair would deplete the wrong recipe, silently.
- **Refuse the whole confirmation at the first conflict** — rejected: with hundreds of items, one taken code would block all.
- **`pos` writes into the catalog** — rejected: `catalog` owns the product (ADR 0.0.0034).
- **Require both permissions** — rejected: only the owner would import, and the manager takes care of the products.
- Do nothing — rejected: the codes would be typed one by one.

## Consequences

- A name changed or a product deactivated in the PDV later does not reach the catalog.
- The preview is as slow as the PDV: it reads every page of the list in the request, and the answer is not paginated.
- A PDV code longer than 60 characters cannot be imported; it shows as `invalid`.
- An import waits for another import of the same restaurant, and for an edition in progress of a product it links.

## References

- Issue #400; `docs/domain/catalog/products.md` §6; `docs/domain/pos/daily-sales.md` §7.
