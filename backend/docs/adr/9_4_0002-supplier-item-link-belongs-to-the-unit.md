---
title: ADR 9.4.0002 — The link between a supplier item and an ingredient belongs to the unit
description: Architecture Decision Record
when-use: Reference before sharing supplier item links between units, before changing what identifies a supplier item, or before adding a mark for items that are not stock
keywords: [adr, inventory, invoice, supplier-item, link, conversion-factor, manage-stock, unit-scope]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 9.4.0002
decision: 'A link maps (unit, supplier tax id, item code, item unit) to an ingredient and a conversion factor; it belongs to the unit, so manage_stock is enough to create or replace it; replacing it affects only later invoices; deleting the ingredient deletes its links, in every unit.'
context_stage: 9.4-invoice-receiving
bounded_context: inventory
---

# ADR 9.4.0002 — Supplier item link

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.4, issue #352). §2 (per unit) is a product question: the recommended
option was applied, it is reversible, and it is listed in the PR for the owner.

Its declared limit was closed by
[ADR 9.4.0003](./9_4_0003-an-item-that-is-not-stock-is-marked-kept-on-the-invoice-and-never-posted.md)
(the mark "not stock").

## Context

- The invoice names the product by the supplier's own code and sells it in the supplier's own unit
  ("CX", "FD", "SC"). Nothing in the file says which ingredient it is or how much a box holds.
- The link has to be remembered, so that the next invoice of the supplier enters without questions.
- The ingredient is shared by the restaurant, and a manager is a member of some units.
  [ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md) gives the
  owner what changes every unit, and the manager what changes only his.

## Decision

1. **The key is the supplier's tax id, the item code and the commercial unit, exactly as the invoice
   writes them.** The same code sold as "CX" and as "UN" needs two factors. The description is not in
   the key: suppliers edit it.
2. **The link belongs to the unit.** A wrong factor would then spoil the stock of one unit, by the
   hand of someone who manages that unit, and `manage_stock` is enough. The price is that each unit
   links the item once.
3. **Linking again replaces.** Entries already recorded do not change; the invoice that entered wrong
   leaves by reversal (ADR 9.4.0001 §5).
4. **The link does not keep an ingredient alive.** Deleting an ingredient without entries deletes its
   links in every unit (`ON DELETE CASCADE`), and the item is pending again. This is the one effect a
   manager has on another unit: no stock changes there, and the next invoice asks for the link again.
   ADR 9.2.0002 §2 allows the deletion because it "leave[s] every other unit's data as it was"; since
   this Stage that is true of the stock, and not of the links.

```
[decision:C] link-scope — does the link belong to the unit or to the restaurant?
Escolha: unit, through manage_stock · Alternativas: restaurant, written by any manager (one unit changes the stock of the others); restaurant, written by the owner (the manager with the invoice in hand stops) · Degrau (C): 1
Base: ADR 9.2.0002 §2 and ADR 0.0.0023 (who changes something shared needs reach over everything it touches)
Verificado: não verificado (§4.2) — project rules, no external source
Configuração candidata: a restaurant link used when the unit has none · Reversível: sim (a later migration may merge equal links)
```

## Alternatives considered

- Match by the bar code of the item (`cEAN`) — rejected: optional in the layout and absent from
  produce; it would be a suggestion, not a key.
- Refuse to delete an ingredient that has a link — rejected: a mistyped ingredient could not be
  deleted once linked, and there is nothing in the ledger to protect.
- Do nothing (choose the ingredient at every invoice) — rejected by the Stage.

## Consequences

- A restaurant with many units links the same item many times. If that hurts, the candidate above
  adds a fallback without touching what exists.
- **Declared limit:** every item needs a link, also what is not stock (freight, a cleaning product).
  A mark "not stock" is a question listed in the PR.

## References

- Issue #352; roadmap Stage 9.4; `docs/domain/inventory/stock-ledger.md`.
- [ADR 0.0.0023](./0_0_0023-rename-and-delete-job-function-need-reach-over-its-units.md).
