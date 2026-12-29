---
title: ADR 13.1.0002 — A payment is identified by the restaurant and the period it pays, so recording it again changes nothing
description: Architecture Decision Record
when-use: Reference before adding a second way to record a payment (provider notice), before adding an idempotency key to billing, before allowing a payment for an arbitrary period, or before adding an undo
keywords: [adr, billing, payment, idempotency, period, advisory-lock, manual-payment, webhook]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.1.0002
decision: 'A payment is keyed by (restaurant, first day of the period); only the next unpaid period can be paid; recording the same period with the same amount and day returns the stored result without extending the subscription, and with a different amount or day is refused; the decision is a pure domain function the repository runs under a lock per restaurant, writing subscription and payment together.'
context_stage: 13.1-billing-domain
bounded_context: billing
---

# ADR 13.1.0002 — Identity of a payment

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.1, issue #356). Closed by convention (record below).

## Context

- Acceptance criterion: marking the same payment twice does not extend the subscription twice.
- "The same payment" is a business question. The admin may click twice, retry after a lost response,
  or two admins may mark the same bank transfer from two screens.
- The provider delivers notices *at least once*, and reports one payment through more than one event:
  for card and boleto, `PAYMENT_CONFIRMED` and later `PAYMENT_RECEIVED` (Asaas documentation).

## Decision

1. **The key is the period.** A payment pays one month, and a month is paid once. The caller names the
   first day of the period it is paying, which the API shows as the next one.
2. **Same period, same amount and same day received: the stored result.** Who recorded it and when do
   not count. **Different amount or day: refused**, because answering "done" would hide a mistake.
3. **Only the next period can be paid.** A stale screen gets a refusal that says which one is next.
4. **The domain decides under the lock.** `record_payment(tenant, starts_on, settle)` locks the
   restaurant, reads the subscription and the payment of that period, calls the pure `settle` and
   writes both rows, or none. It is the form of `record` in
   [ADR 9.2.0001](./9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md) §2. A writer that
   skipped the lock would hit the primary key.
5. **The provider's own reference comes with Stage 13.3**, in its own column and unique key, as
   external origins do in the stock ledger (same ADR, §6). No column is reserved now.

```
[decision:C] payment-identity — what makes two records the same payment?
Escolha: restaurant and period · Alternativas: client-generated idempotency key; receipt number typed by the admin · Degrau (C): 1
Base: issue #356 (criterion) · ADR 9.2.0001 (decide under lock) · Asaas docs, "Implemente idempotência em Webhooks" and "Eventos de cobrança"
Verificado: não verificado (§4.2) — the pages were read in this session through a summarizing fetch, not by an independent verifier
Configuração candidata: extra unique key on the provider charge (13.3) · Reversível: sim
```

## Alternatives considered

- Client-generated key — rejected: two admins on two screens generate two keys for one transfer.
- Receipt number — rejected: cash has none, and typing it differently twice would extend twice.
- Do nothing (extend on every call) — rejected: it is the defect the issue names.

## Consequences

- Paying three months in advance is three records.
- **Declared limit:** there is no undo. A payment recorded by mistake gives one period to the
  restaurant, and correcting it needs the database. An undo route is a question for the owner.
- A restaurant that pays the same period by hand and through the provider has the second one refused.
  Stage 13.3 has to decide what to do with that money; the refusal keeps it from passing unnoticed.

## Notes

- 2026-12-28 (Stage 13.3): the column and unique key of §5 are in `subscription_charges`, and the
  money of a month already marked by hand pays the following one
  ([ADR 13.3.0001](./13_3_0001-one-charge-per-period-issued-on-request.md) §3).

## References

- Issue #356; `docs/domain/billing/subscription.md` §4.
- ASAAS. **Eventos de cobrança (webhook)**; **Implemente idempotência em Webhooks**. Available at:
  https://docs.asaas.com/docs/webhook-para-cobrancas and
  https://docs.asaas.com/docs/como-implementar-idempotencia-em-webhooks. Accessed: 28 Dec. 2026.
