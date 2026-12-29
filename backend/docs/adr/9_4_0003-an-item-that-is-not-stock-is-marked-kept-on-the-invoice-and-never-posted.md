---
title: ADR 9.4.0003 — An invoice item that is not stock is marked by a person, kept on the invoice and never posted to the ledger
description: Architecture Decision Record
when-use: Reference before changing what an invoice does with an item that is not an ingredient, before deriving "not stock" from anything but a person's choice, or before storing more of the invoice than its header
keywords: [adr, inventory, invoice, supplier-item, not-stock, mark, freight, unit-scope, manage-stock]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 9.4.0003
decision: 'A supplier item is either linked to an ingredient or marked as not stock, in the same row of supplier_item_links, so one replaces the other; the mark has the key and the reach of the link; a marked item does not block the invoice, has no ledger line and is copied to invoice_not_stock_items; an item with neither still refuses the invoice.'
context_stage: 9.4-invoice-receiving
bounded_context: inventory
---

# ADR 9.4.0003 — Invoice items that are not stock

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issue #445, which gives the reach of the mark, that it can be undone, that
the item shows on the stored invoice and never reaches the ledger). Two product questions had the
recommended option applied and are listed in the PR: §4 (an invoice with only marked items enters)
and §5 (the value of the item is kept).

Closes the declared limit of [ADR 9.4.0002](./9_4_0002-supplier-item-link-belongs-to-the-unit.md)
("every item needs a link, also what is not stock"). Narrows
[ADR 9.4.0001](./9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md) §2: one
ledger line per item **that is stock**.

## Context

- Invoices bring freight, cleaning products and utensils. With only the link available, the person
  either invents an ingredient or cannot enter the invoice.
- The invoice row holds only the header. What each item did is read from the ledger, and an item that
  never gets there would leave no trace.

## Decision

1. **One row, two states.** In `supplier_item_links`, `ingredient_id` and `factor` are both set (the
   link) or both null (the mark), by `ck_supplier_item_links_linked_or_marked`. The primary key is the
   item in the unit, so an item cannot be linked and marked at once, also under concurrent requests:
   the last one stays. In the domain they are two types, `SupplierItemLink | NotStockItem`.
2. **The mark is set and undone by `PUT /units/{unit_id}/supplier-items/not-stock`**, with
   `not_stock` true or false, under `manage_stock`. Linking an item replaces its mark, through the
   route that already exists and with the same body. Undoing deletes only a mark: a link saved in
   between stays.
3. **Silence is never a decision.** An item with neither link nor mark is pending, and refuses the
   invoice as before. Nothing is inferred from the description or from the tax codes.
4. **The invoice still enters whole or not at all.** Marked items have no ledger line, and the domain
   refuses a line for one. An invoice with only marked items enters, with no line: it is then known as
   received, and is not offered again.
5. **The invoice keeps a copy of its marked items** in `invoice_not_stock_items` (number, code, unit,
   description, quantity and value, as written). It is written in the transaction of the entry, and
   changing the mark later does not change it.

```
[decision:C] not-stock-row — where does the mark live?
Escolha: the row of the link, without ingredient and factor · Alternativas: a table of its own (the exclusion needs a trigger or a lock over two tables); a system ingredient "not stock" (shows in lists, recipes and counts, and has a balance) · Degrau (C): 1
Base: ADR 9.4.0002 §1 and §2 (same key and same reach) · issue #445
Verificado: não verificado (§4.2) — project rules, pinned by test_supplier_item_link_repository_laws.py and test_schema.py
Configuração candidata: nenhuma · Reversível: sim (the downgrade of 0038 deletes the marks)
```

## Alternatives considered

- Optional fields in `PUT …/supplier-items` — rejected: three valid combinations of the body to
  validate, and a client that forgets the ingredient would mark or clear an item by accident.
- Skip the item in one invoice only — rejected: it would ask again at the next one.
- Store every item of the invoice — rejected for now: the ledger already tells the others.
- Do nothing — rejected by the issue.

## Consequences

- A mistaken mark hides goods from the stock in every later invoice of that supplier. The preview
  shows the marked item in every invoice, and undoes it there.
- Who marked is not recorded, as with the link.
- Undoing a mark does not post the item of an invoice already received: reverse it and enter it again.
- Rolling back `0038` deletes the marks and the copies; those items are pending again.

## References

- Issue #445; `docs/domain/inventory/stock-ledger.md` §8.
