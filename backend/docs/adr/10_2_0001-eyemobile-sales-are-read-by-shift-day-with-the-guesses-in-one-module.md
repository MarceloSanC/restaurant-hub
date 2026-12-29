---
title: ADR 10.2.0001 — Eyemobile sales are read through a vendor-neutral port, by shift day, with every guess about the API in one module
description: Architecture Decision Record
when-use: Reference before changing the Eyemobile client, before the live validation (Stage 10.6), before importing products (10.5), or before adding another PDV
keywords: [adr, pos, eyemobile, pdv, sales-feed, shift, personal-data, rate-limit, retry]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.2.0001
decision: 'The SalesFeed port returns whole days of sold products already summed by code; the Eyemobile adapter dates each sale by the opening day of its shift, drops cancelled sales and every customer field while parsing, fails the whole read instead of returning part of it, and keeps what the public specification does not state in assumptions.py, to be confirmed in Stage 10.6.'
context_stage: 10.2-eyemobile-adapter
bounded_context: pos
---

# ADR 10.2.0001 — How Eyemobile sales are read

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.2, issue #372). That cancelled sales stay out, that the day is the one the
shift opened, and that no customer data is kept are given by the issue. The rest is closed by convention.

## Context

- The only source is the public specification, version 1.10.0. Nobody has called the API: the keys come
  from Eyemobile support, and Stage 10.6 validates with them.
- The specification contradicts itself: `quantity` of an item is a `string` with format `date-time`;
  `data` of `/points` and `/products` is an object, while the text calls it a collection; `shift.date` is a
  `date` in the text and a `date-time` in the schema.
- A sale answers with the customer's name, document, phone, address and birthday, the card holder's
  name, and the fiscal XML.
- The documented statuses are 200, 400, 401, 404 and 500. No request limit is documented.

## Decision

1. **Port `SalesFeed`** (`application/ports/out/sales_feed.py`), in our terms: shops, products, and the
   sales of a shop in a range of days. Its laws run against the fake and against the adapter over a
   loopback server. Another PDV is another adapter (ADR 0.0.0034 §5).
2. **The day comes from the shift**, `shift.date`. The API filters by the instant of the sale, so the
   adapter asks for one day before the range and two after it, and keeps the sales whose shift opened inside it.
3. **Fields are picked, never copied.** The adapter reads the identifier, type, cancellation, shop, shift
   date, total, and per item the product, quantity and total. Nothing else leaves the parsing function.
   No log or error carries a body, a header or a URL.
4. **All or nothing.** A page that fails, a sale without a readable day, a value that is not a number or
   is negative fails the read, as an answer out of the specification. The API sends floating point, so the sum of the
   day is rounded once, to cents and to grams; the file, which a person can correct, is refused instead.
   A name too long or with control characters is trimmed: it does not change the sale.
   Pages are read in sequence; a sale seen twice, because the list moved between pages, counts once.
5. **Failure handling.** Network failure, timeout, 408, 429 and 5xx are repeated, three attempts in all, waiting
   1 s and 2 s, or what `Retry-After` asks up to 10 s. The whole operation has 50 s. After that,
   429 is "busy" and the others "unavailable". 401 and 403 are "keys refused" and are not repeated. Redirects are not followed,
   because they would carry the keys to another address.
6. **`assumptions.py` holds every guess**: which types are sales, the product code (`product.id`),
   the reading of `shift.date`, the range asked, the item total as the amount charged. The list for the
   live validation is in `docs/domain/pos/daily-sales.md` §8.
7. **What may not match the till is counted, not hidden**: refunds, which are not deducted, and sales
   whose items do not add up to their total. Both counts reach the answer of the sync and the log.

```
[decision:C] pdv-product-code — which field of Eyemobile is "the code the PDV uses"?
Escolha: product.id · Alternativas: sku; gtin · Degrau (C): 4
Base: Eyemobile API 1.10.0: product `id` is "identificador do produto", required; `sku` ("SKU - Unidade de manutenção de estoque") is not in the required list of product · ADR 0.0.0034 §2
Verificado: sustenta (2026-12-28, evidence-verifier: specification 1.10.0, `GET /products` and the item of `GET /transactions`); completeness read by decision-reviewer
Configuração candidata: sku, if the pilot fills it for every product · Reversível: sim (one function; the days can be synced again)
```

## Alternatives considered

- **Filter `cancelled` and `types` in the query** — rejected: how the API reads those parameters is one
  more guess, and a wrong one would return an empty day that looks right. The adapter filters.
- **Date by the instant of the sale** — rejected by the issue: 1 am belongs to the previous day.
- **`POST /synchronizations/transactions/lock`** — rejected: it changes state on their side, and a read that
  fails after the lock would need repair.
- **Skip the sale that does not parse** — rejected: the day would be short and look right.
- **A shared HTTP client with the RHiD adapter** — postponed: the retry loop is alike, and the
  authentication, pages and deadline are not. A third client is the moment to extract it.
- Do nothing — rejected: Stages 10.3 to 10.5 depend on it.

## Consequences

- If a guess is wrong, one module and its test change.
- A shift left open for more than a day past its opening day loses the later sales.
- The file of Stage 10.1 uses the code the restaurant typed. If it is not `product.id`, the same product
  has one code in the file and another in the sync, until 10.6 settles which.
- `catalog` keeps one code per product for the whole restaurant. If Eyemobile gave each shop its own id for the
  same product, only one unit would match; it is in the list for 10.6.
- The two counts of §7 are not stored: whoever opens the month later does not see them. If 10.6 shows that
  they are not zero in practice, the day needs a column for them, or the refund has to be deducted.
- Reading a day costs the pages of four days.

## References

- Issue #372; [ADR 7.1.0001](./7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md) (the model).
- EYEMOBILE. **Eyemobile API**, version 1.10.0. https://docs.eyemobile.com.br/docs.json. Accessed: 28 Dec.
  2026. SHA-256 `f409c722d81c92a07cfeb179b9bd034bd3694c9939a02703a70ceb6f345a1a87`.
