---
title: ADR 13.3.0001 — Each period is paid by one charge that the owner asks for, saved before the provider is called
description: Architecture Decision Record
when-use: Reference before touching IssueChargeUseCase, ChargeRepository or the PaymentProvider port, before adding automatic card renewal, before deciding which month a payment covers, or before writing another provider adapter
keywords: [adr, billing, payment-provider, port, charge, asaas, invoice-url, external-reference, idempotency, lost-response, card, pix, boleto]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.3.0001
decision: 'The owner asks for the charge of the next period and pays it on the provider page; no provider subscription is created. The charge is saved here, with a random reference sent as externalReference, before the provider is called; one is pending per restaurant. A confirmed charge pays the next period as of the confirmation, once, under the subscription lock.'
context_stage: 13.3-payment-gateway-adapter
bounded_context: billing
---

# ADR 13.3.0001 — One charge per period, on request

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.3, issue #369). Supersedes
[ADR 13.1.0003](./13_1_0003-payment-provider-port-speaks-of-collections-and-charges.md): its points
2 (payment on the provider's page), 3 (`PAID` is the confirmation) and 7 (notices are inbound work)
remain and are restated here; the recurring collection leaves.

## Context

- ADR 13.1.0003 chose a recurring collection because it is the only model in which a card can be
  charged every month without us holding it. It left one thing to check: whether a card typed on the
  hosted page of one subscription charge is used for the next.
- **The public documentation does not say.** It states that a subscription charge by card is
  attempted by Asaas at the due date, and accepts `CREDIT_CARD` without card fields, but no page says
  what is attempted when the card was typed on the `invoiceUrl`.
- The amount of our subscription follows the number of units.
- Creating a charge has no idempotency key. The documentation asks for an internal identifier, sent
  as `externalReference`, together with control of retries and concurrency on our side.

## Decision

1. **One charge per period, when the owner asks.** The owner picks card, Pix or boleto and receives
   the page of the provider. No type of the port has card data, and a test pins the fields.
2. **The port has four operations:** register the payer, issue a charge, read it as it is now, cancel
   it. The laws are L-PP1 to L-PP6 in the port. `PAID` is the confirmed payment, not the settlement.
3. **The period is decided at confirmation, not at the request.** A confirmed charge pays the next
   period as of that moment. In between, the administrator may have marked the same month by hand, or
   the subscription may have been suspended and restarted; the money of the restaurant then buys the
   following month instead of being refused.
4. **The charge is saved before the provider is called**, with a random reference of ours. If the
   answer is lost, the next request looks for that same reference and resumes the charge. One charge
   is pending per restaurant (partial unique index), and a second simultaneous request is refused
   with 409 through a lock that does not wait.
5. **A pending charge is reused while it serves.** Another method, payer or amount cancels it at the
   provider first and only then closes it here. If it was already paid, it is recorded and nothing new
   is charged. A closed charge still pays if its money arrives (a boleto may be paid at the bank after
   the cancellation).
6. **A charge pays once.** `settle` takes the lock of the subscription (ADR 13.1.0002 §4), reads the
   charge again and writes subscription, payment and charge together, or nothing.
7. **Name, document and e-mail of the payer go through and are not stored.** Only the payer id of
   the provider stays, with the account that asked: an administrator acting as owner can ask too, and
   what the session does is attributed to them
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md) §1).
8. **The amount is the monthly amount when the charge is asked for**; without a price, 409. A unit
   created or removed later changes the next charge, or this one if the owner asks again. This closes
   the rule that ADR 13.1.0003 left for this Stage.
9. **The due date is the first day of the next period, or tomorrow** when it has already started.

```
[decision:C] charge-model — provider subscription or one charge per period?
Escolha: one charge per period, issued on request · Alternativas: subscription with CREDIT_CARD and the invoiceUrl; hosted Checkout with chargeTypes=RECURRENT · Degrau (C): 4
Base: docs.asaas.com/docs/faq-assinaturas "Cartão de crédito | O Asaas gera a cobrança e realiza a tentativa de pagamento no vencimento" · no public page states whether the card typed on the invoiceUrl is reused · issue #369 (brief: if the documentation does not say, one charge per period)
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: the negative holds; the sentence above was added because the documentation states it without conditions)
Configuração candidata: recurring card through the hosted Checkout · Reversível: sim (another operation in the port; the stored charges stay valid)

[decision:E] charge-idempotency — how is a charge not created twice after a lost response?
Escolha: reference saved first, sent as externalReference and searched before creating, one request at a time · Alternativas: retry the POST; create first and save after
Base: docs.asaas.com, "Cobrança duplicada após retry sem idempotência" "O `externalReference` pode ajudar a relacionar e localizar a cobrança, mas deve ser utilizado junto ao controle interno de retries e concorrência."
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- Provider subscription — rejected: its gain is the automatic card, which the documentation does not
  confirm for the hosted page, and it adds an agreement at the provider to keep in step with ours.
- Hosted Checkout with recurring card — not now: documented and card-only, it is the way to automatic
  renewal once there is an account to test it. Recorded as the candidate.
- Naming the period in the charge — rejected: the money of a month already marked by hand would have
  no destination.
- Do nothing (only the administrator marks payments) — stays as the behavior without a credential.

## Consequences

- The owner comes back every month, also when paying by card, and types the payer data again when
  asking for a new charge.
- Money that arrives through the provider for a month already marked by hand pays the following one;
  there is no automatic refund. **Declared limit:** in the other order, an administrator who marks by
  hand the month the provider has just paid, with the same amount and day, gets the stored result
  (ADR 13.1.0002 §2), and nothing says there were two transfers.
- The period is decided on the day the confirmation is processed. A boleto paid on the last day of
  the grace period and confirmed after it finds the subscription suspended, which restarts on that
  day: the suspended days are not charged and the billing day moves.
- A restaurant in a trial with no end that asks for a charge and pays it leaves the trial, at the
  price of the plan. Commercial agreements stay with the administrator, who marks those payments.
- **For Stage 13.4:** `POST /subscription/charges` and the notice route have to stay outside the
  restriction of an overdue or suspended restaurant, or it could not pay its way out.
- **For whoever creates the cancellation route:** cancel the pending charge too. A closed or old
  charge that is paid undoes the cancellation.
- Asking for a charge takes from 3 to 7 calls to the provider and may last more than a minute if it is
  slow. The lock of the request uses a database connection of its own, outside the pool, so slow
  requests cannot leave the rest of the API without connections. Each one still occupies a thread.
- The provider keeps the name, document, e-mail and our restaurant id of each payer. There is no
  operation to erase them there: a request for deletion is handled in its panel.
- The adapter was tested against a server built from the public documentation. What only the real
  account proves is listed in `docs/domain/billing/subscription.md` §7.

## References

- Issue #369; `docs/domain/billing/subscription.md` §5 and §7.
- ASAAS. **FAQ - Assinaturas**; **Criar nova cobrança**; **Cobrança duplicada após retry sem
  idempotência**; **Cobranças via cartão de crédito**. Available at: https://docs.asaas.com. Accessed:
  28 Dec. 2026.
