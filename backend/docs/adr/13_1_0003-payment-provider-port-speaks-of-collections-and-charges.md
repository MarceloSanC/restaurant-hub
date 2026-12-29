---
title: ADR 13.1.0003 — The payment provider port speaks of recurring collections and their charges, and never of card data
description: Architecture Decision Record
when-use: Reference before writing the payment provider adapter or its webhook (Stage 13.3), before adding a method to PaymentProvider, before choosing another provider, or before accepting any card field
keywords: [adr, billing, payment-provider, port, asaas, card, pix, boleto, webhook, recurring, pci]
status: superseded
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.1.0003
superseded_by: "13.3.0001"
decision: 'PaymentProvider has four operations (start, change the amount of, and stop a recurring collection, and list its charges); the restaurant pays each charge on a page hosted by the provider, by card, Pix or boleto; PAID means confirmed, not settled; no type carries card data; receiving notices is an inbound adapter of Stage 13.3.'
context_stage: 13.1-billing-domain
bounded_context: billing
---

# ADR 13.1.0003 — Payment provider port

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`superseded`

> **Superseded (2026-12-28) by [ADR 13.3.0001](./13_3_0001-one-charge-per-period-issued-on-request.md)**
> (Stage 13.3, issue #369): the public documentation does not say whether a card typed on the hosted
> page is reused, so each period is one charge asked for by the owner, without a provider
> subscription. The text below is the record of the decision until then.

`accepted` — 2026-12-28 (Stage 13.1, issue #356). The owner decided on one provider with card, Pix and
boleto. The shape follows the public documentation of Asaas, the candidate; no account was created
and no call was made. Nothing calls the port yet, so its shape can still change in Stage 13.3.

## Context

What the documentation of Asaas says (read on 2026-12-28):

- A subscription (`POST /v3/subscriptions`) takes customer, `billingType` (`UNDEFINED`, `BOLETO`,
  `CREDIT_CARD`, `PIX`), value, `nextDueDate`, cycle and an `externalReference` of ours. With
  `UNDEFINED`, the payer chooses the method on the payment page.
- It generates one charge per cycle, each with its own id, status and `invoiceUrl`, the hosted page.
- Changes to the value reach the next charges; the ones already created stay as they are by default.
- Removing it also deletes pending and overdue charges; paid ones stay.
- Card: `PAYMENT_CONFIRMED`, then `PAYMENT_RECEIVED` 32 days later. Pix: only `PAYMENT_RECEIVED`.
  Boleto: both. `PAYMENT_CONFIRMED` is "paid, balance not yet available".
- Notices are delivered at least once, with a stable event id.

## Decision

1. **The unit of the port is the recurring collection and its charges**, not the payment method. It is
   what card, Pix and boleto share, and the only model in which a card can be charged every month
   without us holding it.
2. **Payment happens on the provider's page.** `Charge.payment_page_url` is all we show. No type has
   card number, expiry, code or token, and a test pins the list of fields.
3. **`PAID` is the confirmed payment.** Waiting for the settlement would leave who paid by card
   overdue for a month. A later refund or chargeback appears as `REFUNDED`.
4. **`method` is optional.** Empty lets the payer choose at each charge.
5. **One collection per restaurant** (law L-PP1): starting again returns the same reference. The
   page of Asaas shows no idempotency key for this; the adapter finds the open one by
   `externalReference`.
6. **`list_charges` is also the recovery path** when a notice is lost.
7. **Notices are not in this port.** Receiving, authenticating and deduplicating them is inbound work
   of Stage 13.3. It must act on the charge, not on the event: confirmation and settlement are two
   events, with different ids, about one payment.

```
[decision:C] provider-port — charge by charge or recurring?
Escolha: recurring collection that generates charges · Alternativas: we create one charge per month; expose each method separately · Degrau (C): 2
Base: Asaas docs, "Criar nova assinatura", "Remover assinatura", "Eventos de cobrança"
Verificado: não verificado (§4.2) — read in this session through a summarizing fetch; Stage 13.3 rechecks against the sandbox before writing the adapter
Configuração candidata: another provider with subscriptions and a hosted page · Reversível: sim (no consumer and nothing persisted)
```

## Alternatives considered

- One charge per month created by us — rejected: it needs a scheduler, and the card would be typed
  again every month.
- Card form of our own, with the provider's token — rejected: card data would pass through our page,
  with the security obligations that brings, for no gain in v1.
- Do nothing (port only in Stage 13.3) — rejected: the issue asks for it with its fake and laws.

## Consequences

- Stage 13.3 writes one adapter and runs the same laws on it.
- **To check in the sandbox:** the documentation read does not say whether a card paid on the hosted
  page of a subscription charge is reused for the next ones. If not, the restaurant that pays by card
  comes back to the page every month, and the port does not change.
- The number of units changes the amount. Calling `change_amount` when a unit is created or removed is
  a rule of Stage 13.3.

## References

- Issue #356; `docs/domain/billing/subscription.md` §5.
- ASAAS. **Criar nova assinatura**; **Remover assinatura**; **Eventos de cobrança (webhook)**.
  Available at: https://docs.asaas.com/reference/criar-nova-assinatura,
  https://docs.asaas.com/reference/remover-assinatura and
  https://docs.asaas.com/docs/webhook-para-cobrancas. Accessed: 28 Dec. 2026.
