---
title: ADR 9.1.0001 — A product is deactivated, never deleted, keeps its PDV code while inactive, and is edited whole under an optimistic version
description: Architecture Decision Record
when-use: Reference before adding a delete route to products, before changing what the PDV code uniqueness covers, before making group or name unique, or before changing how the product list is paged
keywords: [adr, catalog, product, soft-delete, pos-code, uniqueness, optimistic-lock, pagination]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 9.1.0001
decision: 'Products have no delete route: PUT /products/{id} replaces the whole record (name, group, pos_code, active) over expected_version and returns 409 when another edit came first; the PDV code is unique per tenant by an index that also covers inactive products; the name is not unique and the group is a free label; GET /products pages by limit (default 100, max 200) and offset and answers has_more.'
context_stage: 9.1-catalog-products
bounded_context: catalog
---

# ADR 9.1.0001 — The life of a product

## Status

`accepted` — 2026-12-28 (Stage 9.1, issue #340).

## Context

- `catalog` owns the sold product; the recipe, in `inventory`, keeps its id as an opaque
  column (ADR 0.0.0034 §3), and bounded contexts have no foreign keys between them (ADR 0.0.0034
  §Context, ADR 3.3.0002).
- The facade edges go from those modules to `catalog` and form no cycle (ADR 0.0.0034). `catalog`
  therefore cannot ask them whether a product is in use.
- Sales arrive by PDV code, possibly days after they happened (ADR 0.0.0034 §2).
- Owner and managers edit the same catalog, possibly at the same time.

## Decision

1. **No delete, only deactivate and reactivate.** The guarded delete that job functions have (ADR
   3.2.0005) works because the reference is inside the same BC. Here the reference is in
   another BC, and the check needs a reverse port, as ADR 4.1.0006 §3 designed for staff. There is
   no consumer to answer it yet.
2. **The PDV code stays taken while the product is inactive.** A late sale must still find its
   product, and only one. To reuse a code, someone clears it from the inactive product on purpose. The rule is a unique
   constraint on `(tenant_id, pos_code)`; `NULL` does not conflict. There is no previous check: the
   write decides, also between two simultaneous creations.
3. **One edit operation, the whole record, over `expected_version`.** The write is
   `UPDATE … WHERE version = :expected`, the form of ADR 4.8.0001 §2. A stale version gets 409 with
   both versions; the editor reads again.
4. **The name is not unique.** The code identifies the product for the sale; a duplicate name is
   visible in the list and harmless.
5. **The group is a free label, not an entity.** Nothing depends on it besides grouping the list.
6. **Pages of 100, at most 200**, by name and id, with `has_more` instead of a total. The number is a
   premise: no restaurant's catalog was measured.

```
[decision:C] product-removal — can a product be deleted?
Escolha: deactivate only · Alternativas: delete always; delete when unused, asked through a reverse port · Degrau (C): 1
Base: ADR 0.0.0034 (one-way edges, opaque product id) · ADR 3.3.0002 (no cross-BC FK) · issue #340 (desativar em vez de apagar quando houver uso)
Verificado: parcial→corrigido (evidence-verifier and decision-reviewer, 2026-12-28): consumers restated, ADR 4.1.0006 added
Configuração candidata: nenhuma · Reversível: sim (a delete route can be added later; a deleted row cannot be restored)
```

```
[decision:C] pos-code-scope — does an inactive product keep its PDV code?
Escolha: yes, one unique constraint over all products of the tenant · Alternativas: partial unique index over active products · Degrau (C): 1
Base: ADR 0.0.0034 §2 (the sale is joined by code) · issue #340 (código do PDV único por restaurante quando preenchido)
Verificado: sustenta (evidence-verifier, 2026-12-28); limits below added after the decision-reviewer
Configuração candidata: nenhuma · Reversível: sim (relaxing to a partial index needs no data change)
```

## Alternatives considered

- **Delete with a reverse port** (each consumer answers "in use?") — the form ADR 4.1.0006
  §3 ratified for staff. Rejected now: the modules that would answer do not exist, and the product
  row is small. It can be added when a consumer exists and someone needs it.
- **Unique code only among active products** — rejected: after a code is reused, a late sale would
  match two products.
- **PATCH with partial fields** — rejected: two partial edits over different fields would still need
  the version, and "not sent" versus "clear" would need a convention.
- **Do nothing about concurrency** — rejected: the last write would silently erase the other one.

## Consequences

- A product created by mistake stays in the database, hidden from the default list.
- The code is matched as it is **now**. Clearing or changing it, in an active product too, makes a
  late or redone day (Stage 9.6) match the new owner of the code. Stage 9.6 decides whether that needs
  history.
- A product has one code for the whole restaurant. If two shops of the same PDV use different codes
  for the same dish, the second one stays pending. To confirm with the pilot in Stage 10.3.
- The import from the PDV (Stage 10.5) can meet a code held by an inactive product, and gets the
  conflict; it decides between reactivating and skipping.
- The offset page can repeat or skip an item if someone creates a product between two pages. It is
  accepted for a small list read by its own editors.

## References

- Issue #340; [`docs/domain/catalog/products.md`](../domain/catalog/products.md).
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 3.2.0005](./3_2_0005-job-function-has-no-lifecycle-state.md),
  [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md),
  [ADR 4.1.0006](./4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md),
  [ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md).
