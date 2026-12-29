---
title: ADR 13.3.0002 — A payment notice only says which charge to look at; the state comes from the provider
description: Architecture Decision Record
when-use: Reference before touching POST /webhooks/asaas, before reading another field of a notice, before adding a route without an actor, before queueing notices, or before reacting to refunds
keywords: [adr, billing, webhook, notice, asaas, asaas-access-token, authentication, idempotency, ordering, replay, forged, tenant-isolation, credential]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.3.0002
decision: 'POST /webhooks/asaas exists only when ASAAS_API_KEY and ASAAS_WEBHOOK_TOKEN are both set. It checks the asaas-access-token header in constant time before reading the body, takes only payment.id from it, and reads the charge from the provider. The restaurant comes from the charge we saved. Repeated, reordered or forged notices therefore change nothing. It answers 200 when received and 503 when the charge could not be checked.'
context_stage: 13.3-payment-gateway-adapter
bounded_context: billing
---

# ADR 13.3.0002 — The payment notice is a hint

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.3, issue #369).

## Context

- The notice arrives from the internet and moves money: whoever forges one gets a free month.
- The documentation of Asaas offers one authentication: a token of ours, repeated in the
  `asaas-access-token` header. There is no signature of the body, so a leaked token is enough to write
  any content.
- The same event can be delivered more than once, and the non-sequential mode does not keep the order.
- Only `HTTP 200` counts as received, within 10 seconds. After 15 consecutive failures the queue of
  that webhook can be interrupted; pending events are kept for up to 14 days.

## Decision

1. **Authenticate before reading.** The token is compared in constant time, against a digest, before
   one byte of the body is read. Missing or wrong is 403, answered by the boundary of billing: it is
   not an account, so it is not a matter for identity. The body is limited to 256 KB.
2. **Read only `payment.id`.** Event, status, value, customer and `externalReference` of the body are
   ignored. The charge is read from the API with the credential of the platform, and that answer
   decides.
3. **The restaurant comes from the charge we saved** (ADR 13.3.0001), never from the notice or from a
   tenant id in the provider. A paid charge we did not ask for changes nothing and leaves a warning.
4. **Repetition and order need no table of events.** Reading the current state makes the order
   irrelevant, and the charge pays once (ADR 13.3.0001 §6). The confirmation and the settlement are two
   events about one charge, so an event id would not be the right key.
5. **200 when received, whatever it changed; 503 when the charge could not be checked**, which makes
   Asaas send it again. The answer does not say whether the charge exists.
6. **Both variables or neither.** With one of them the boot fails. Without both, the route is not
   registered and the administrator keeps marking payments. Outside development and test the boot
   refuses a key that is not of production: in the test environment anyone pays with a test card.
7. **The use case has no actor**, an exclusion of
   [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md): the token is
   the authority, checked at the boundary, and the use case trusts no input beyond an id to look up.
8. **A refund or a dispute does not undo the period.** It leaves a warning in the log. There is no
   undo of a payment yet (ADR 13.1.0002), and doing it alone would suspend a restaurant on a dispute
   that may be won.

```
[decision:E] notice-authentication — how is a notice known to come from Asaas?
Escolha: the token of the asaas-access-token header, checked first · Alternativas: allowlist of IPs; secret in the path
Base: docs.asaas.com/docs/receba-eventos-do-asaas-no-seu-endpoint-de-webhook §4 "Valide o token antes de aceitar a notificação." · docs.asaas.com/docs/faq-de-webhooks (the token goes in every notice when `authToken` is configured)
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: allowlist of the official IPs at the proxy, as a second barrier · Reversível: sim

[decision:E] notice-repetition-and-order — what stops a repeated or late notice?
Escolha: act on the current state of the charge, once per charge · Alternativas: table of event ids; trust the event of the notice
Base: docs.asaas.com/docs/como-implementar-idempotencia-em-webhooks "Os Webhooks do Asaas utilizam o modelo de entrega **at least once**. Por isso, o mesmo evento pode ser enviado mais de uma vez." · docs.asaas.com/docs/faq-de-webhooks "não há garantia de ordem" · docs.asaas.com, limites da API "Use Webhooks para receber as alterações e consultas `GET` quando precisar recuperar o estado atual de um recurso."
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: nenhuma · Reversível: sim

[decision:C] notice-processing — check during the request or in the background?
Escolha: during the request, with a 4 s timeout on the call to the provider · Alternativas: save the event, answer 200 and process it later, as the documentation recommends · Degrau (C): 5
Base: docs.asaas.com/docs/faq-de-webhooks "O Asaas aguarda até **10 segundos** pela resposta do endpoint." · "Eventos pendentes permanecem armazenados por até **14 dias**."
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: queue of notices, when there is a worker · Reversível: sim
```

## Alternatives considered

- Trust the body once the token matches — rejected: one leaked secret would extend any subscription.
- Table of event ids — rejected: it stops the repeated event and not the second event about the same
  payment, and it is one more thing to clean up.
- Save and process in the background — not now: the project has no worker, and a saved notice nobody
  processes is worse than one Asaas sends again.
- Do nothing (the owner asks again and the state is read) — it already works as the recovery path, but
  depends on the owner coming back.

## Consequences

- Each notice costs one read at the provider. Notices about anything but a charge cost none.
- **The 4 seconds are a timeout per network operation, not a ceiling.** Name resolution, more than one
  address, or waiting for the lock of the subscription add to it. An answer after 10 seconds counts as
  a failure and the notice comes again, which is safe. The real time is measured with the account
  (domain §7, P10).
- **This supposes one central API**, with one public https address and one key of the platform. If the
  system is ever installed on the machine of the restaurant (`docs/overview.md` leaves hosting open),
  the key must not go there, and this decision has to be reopened.
- `tests/e2e/test_deny_by_default.py` runs without a credential and does not see this route. The test
  `test_a_credencial_so_acrescenta_a_rota_do_aviso` pins it as the only route the credential adds.
- If the provider's API fails for 15 notices in a row, the queue may stop and has to be reactivated
  in its panel. The recovery is then the owner asking for the charge, or the administrator.
- Asaas documents no signature, so the token must be generated at random and changed if it leaks.

## References

- Issue #369; `docs/domain/billing/subscription.md` §5 and §7; [ADR 13.3.0001](./13_3_0001-one-charge-per-period-issued-on-request.md).
- ASAAS. **Receba eventos do Asaas no seu endpoint de Webhook**; **FAQ de Webhooks**; **Como
  implementar idempotência em Webhooks**; **Limites da API**. Available at: https://docs.asaas.com.
  Accessed: 28 Dec. 2026.
