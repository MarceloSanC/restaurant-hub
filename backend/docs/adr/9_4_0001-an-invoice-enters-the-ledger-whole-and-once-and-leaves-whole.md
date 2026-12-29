---
title: ADR 9.4.0001 — A purchase invoice enters the stock ledger whole, once per restaurant, and leaves whole by reversal
description: Architecture Decision Record
when-use: Reference before changing how an invoice reaches the stock, before storing the XML, before allowing a partial entry or the reversal of a single item, before changing the rounding of the conversion, or before adding another external origin (sales) to the ledger
keywords: [adr, inventory, stock, invoice, nfe, ledger, idempotency, access-key, reversal, rounding, conversion-factor, concurrency]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 9.4.0001
decision: 'The server keeps nothing between the preview and the entry: the file is sent to both. An invoice is one header row plus one ledger line of kind invoice per item, written in one transaction; an item without a link refuses the whole invoice; a partial unique index on (tenant_id, access_key) over the rows not reversed lets one entry in; the converted quantity is the exact product rounded once, half to even, to the scale of the measure; an invoice line is undone only with the whole invoice, and not after a count of any of its ingredients.'
context_stage: 9.4-invoice-receiving
bounded_context: inventory
---

# ADR 9.4.0001 — How an invoice enters and leaves the stock

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 9.4, issue #352). The issue gives the rules (once, whole or nothing,
exact decimal, out by reversal). The refusal in §5 when a count came later is a product question:
the recommended option was applied, it is reversible, and it is listed in the PR for the owner.

Partially supersedes ADR 9.2.0001 §3 ("Excess decimals are refused, not rounded"): still true for a
quantity a person types; the conversion of an invoice item rounds (§4).

Narrowed by
[ADR 9.4.0003](./9_4_0003-an-item-that-is-not-stock-is-marked-kept-on-the-invoice-and-never-posted.md)
(§2: one ledger line per item that is stock).

## Context

- [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md) §6 asks this Stage
  for its own kind, its own reference column and the key that stops a second entry.
- The first invoice of a supplier has items no one linked to an ingredient yet. The person links them
  and only then the invoice can enter.
- Two people may upload the same file at the same moment, and in different units.
- The NF-e carries personal data when the supplier is a rural producer (CPF).

## Decision

1. **Nothing is kept between the steps.** `POST /units/{unit_id}/invoices/preview` answers the items,
   what each one would add and which are pending, and writes nothing. `PUT …/supplier-items` links an
   item ([ADR 9.4.0002](./9_4_0002-supplier-item-link-belongs-to-the-unit.md)). `POST …/invoices`
   receives the same file and enters it. The body is the XML itself, read only up to the limit of
   [ADR 9.3.0001](./9_3_0001-read-the-nfe-xml-with-defusedxml-and-accept-only-authorized-purchases.md).
   The file is not stored, and there is no draft to expire or clean.
2. **Whole or nothing.** The entry is one row in `invoices` and one ledger line of kind `invoice` per
   item, in one transaction. One pending item refuses the invoice with `409 invoice_items_pending`,
   which names the items. An item whose converted quantity rounds to zero, or passes the maximum of a
   quantity, is pending too.
3. **Once per restaurant.** The unique index `uq_invoices_active_access_key` covers
   `(tenant_id, access_key)` where `reversed_at IS NULL`. The header is the first insert of the
   transaction, so the second simultaneous sender waits for the first and is refused with
   `409 invoice_already_received`. The rule is per restaurant and not per unit, because goods arrive
   once; the refusal does not say which unit has it. A reversed invoice may enter again, which is how
   an entry in the wrong unit is corrected.
4. **Conversion is exact and rounded once.** The quantity sold times the factor is an exact `Decimal`
   (at most 15 and 12 digits, inside the 28 of the context), and the product is rounded **half to
   even** to the scale of the measure. ADR 9.2.0001 §3 refuses excess decimals because a person typed
   them; here no one typed the result. The factor is greater than zero, at most 999,999, with up to 6
   places, and a longer one is refused.
5. **An invoice leaves whole.** `POST …/invoices/{invoice_id}/reversals` writes one `reversal` line
   per item and marks the header. A line of an invoice is not reversed alone
   (`409 entry_belongs_to_invoice`): the invoice would stay marked as received with part of it
   missing. If any ingredient of the invoice was counted after the entry, the reversal is refused
   (`409 invoice_precedes_count`), by the rule of ADR 9.2.0001 §5.
6. **Ledgers are always locked in the order of the ingredient id**, after the row of the invoice. The
   entry also holds the ingredients before the ledgers, so none is deleted halfway. The domain decides every line in a pure callback, as in ADR 9.2.0001 §2.

```
[decision:C] invoice-once — what stops the same invoice from entering twice?
Escolha: partial unique index over the invoices not reversed, header inserted first · Alternativas: check before writing (two uploads pass together); unique per unit (the same goods enter two units); unique including the reversed (an entry in the wrong unit could never be corrected) · Degrau (C): 1
Base: ADR 9.2.0001 §6 (each origin brings the key that stops the second entry) · issue #352, acceptance: "a mesma nota não entra duas vezes no restaurante" · test_invoice_concurrency.py
Verificado: não verificado (§4.2) — project rules and tests of this repository, no external source
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] conversion-rounding — how to round quantity times factor?
Escolha: once, at the end, half to even, to the scale of the measure · Alternativas: half up (adds a bias over many entries); refuse a product with excess decimals (a 3-place kg times a 6-place factor would hardly ever pass) · Degrau (C): 3
Base: Python 3.12 `decimal` default rounding, ROUND_HALF_EVEN · ADR 9.2.0001 §3 (scale of each measure)
Verificado: não verificado (§4.2) — the behaviour is pinned by test_conversion_factor.py
Configuração candidata: nenhuma · Reversível: sim (only later entries)
```

## Alternatives considered

- Keep a draft invoice until every item is linked — rejected: a second state to expire, lock and show,
  to save sending a file of a few kilobytes again.
- Enter the linked items and leave the rest pending — rejected by the issue.
- Reverse only the items not counted after the entry — rejected for now: the invoice could then not
  enter again without counting some items twice.
- `multipart/form-data` — rejected: a new dependency to carry one file.
- Do nothing (a manual receipt per item) — rejected: it is the work the Stage removes.

## Consequences

- The person sends the file twice; the frontend keeps it in memory between the steps.
- **One unit can hold an invoice another unit needs.** The rule is per restaurant, so an invoice
  entered in unit A, by mistake or with a forged file, is refused in B until someone who reaches A
  reverses it. If A counted one of its ingredients in the meantime, §5 refuses that too, and B records
  manual receipts. The owner reaches every unit; the manager of B asks.
- **Goods split between units:** the invoice enters whole in one unit. Moving part of it to another is
  a transfer, which is out of scope of Stage 9.2.
- **The link is read again at the entry.** If someone changes a factor between the preview and the
  entry, the new one applies and the answer does not say so; the ledger shows what entered, and the
  reversal undoes it.
- **Declared limits.** The value of the items and the factor used are not stored: average cost is out
  of scope, and the Stage that brings it reads new invoices only. An invoice canceled by the supplier
  after it entered is not detected; the person reverses it.
- **Personal data.** When the supplier is a person, the name and the CPF stay in `invoices`, and the
  CPF in the key of the links, with no expiry: they identify a purchase. Nothing else of the file is
  kept.
- Migration `0015` refuses to go back while the ledger has invoice lines.
- Stage 9.6 (sales) meets the same questions, and may answer §5 differently for a day of sales.

## References

- Issue #352; roadmap Stage 9.4; `docs/domain/inventory/stock-ledger.md`.
- PYTHON SOFTWARE FOUNDATION. **decimal — Decimal fixed-point and floating-point arithmetic**, Python
  3.12. Available at: https://docs.python.org/3.12/library/decimal.html.
