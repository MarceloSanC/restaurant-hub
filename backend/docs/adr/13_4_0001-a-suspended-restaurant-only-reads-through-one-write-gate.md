---
title: ADR 13.4.0001 — A suspended restaurant only reads, enforced by one write gate over every route, switched off by default
description: Architecture Decision Record
when-use: Reference before adding a route that writes without a login, before letting a suspended restaurant do something else, before turning the blocking on, or before caching or failing closed on the subscription read
keywords: [adr, billing, overdue, suspended, read-only, access, write-gate, public-route, fail-open, 403, configuration]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.4.0001
decision: 'With BILLING_BLOCKS_WRITES on, a restaurant whose subscription is suspended or cancelled only reads: one FastAPI dependency placed on the inclusion of every feature router refuses any method other than GET, HEAD and OPTIONS with 403 subscription_read_only, except a short list of routes; the restaurant comes from the token, a write without a valid token outside the list gets 401, a public route that writes to a restaurant must ask billing itself, and a failure to read the subscription lets the write through and is logged.'
context_stage: 13.4-overdue-access-policy
bounded_context: transversal
---

# ADR 13.4.0001 — What a restaurant in arrears can still do

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.4, issue #368). The rule of §1 is the default given by the issue
until the owner answers. §2 to §6 are closed by convention or measurement.

## Context

- The subscription already goes overdue for the grace period (7 days) and then suspended, by date
  alone ([ADR 13.1.0001](./13_1_0001-subscription-status-is-computed-from-stored-dates.md)). Nothing
  reads that state to decide access.
- The rule crosses every bounded context. The modules of Stage 13.6 are no precedent: turning one off
  only changes the menu, and its routes keep answering
  ([ADR 13.6.0001](./13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md) §4).
- Routes without a login that write are coming: the payment notice (13.3), the order by table code
  (11.4), the public sign-up (13.5) and the courier's link (12.4). No token says which restaurant
  they write to.
- There is no real charge yet, so nobody may be blocked by this delivery.

## Decision

1. **Suspended and cancelled only read; trial, active and overdue do everything.** It is
   `SubscriptionStatus.is_read_only`, in the domain. `BILLING_BLOCKS_WRITES` (default `false`) turns
   the effect on; while off the gate is not even mounted.
2. **One gate, by HTTP method.** `WriteGate` (`write_gate.py`) is a dependency on the inclusion of
   every feature router in `app.py`, so a new route is born behind it. `GET`, `HEAD` and `OPTIONS`
   pass; everything else is a write, including a `POST` that only computes (schedule evaluation,
   autofill and invoice previews): they only serve who is about to write. It runs before the
   permission check and before the fields are validated; a body that is not JSON is still 422.
3. **The exceptions are `OPEN_WRITES`**, each with its reason: login, refresh, logout, asking for a
   password reset and setting the password. Reading the subscription is a `GET`. The route by which
   the owner pays joins the list when it exists (13.3).
4. **The restaurant is the one of the token.** An account without a restaurant (platform
   administrator) passes, including to mark a payment. An administrator acting as owner carries the
   restaurant in the token and follows its rule
   ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).
5. **A write without a login never slips by.** With the blocking on, a write without a valid token
   and outside the list gets the 401 of identity. `test_write_gate_covers_every_route.py` finds such a
   route before that, with two ways out, both in `OPEN_WRITES`:
   - it must work for a suspended restaurant (the payment notice), or there is no restaurant yet
     (the public sign-up): state why;
   - it writes to a restaurant (the order by table code): **that write is refused too**. Its use case
     resolves the restaurant from the resource and asks `BillingWriteAccessFacade.accepts_writes`. It
     answers with its own neutral error: the customer is not told about the subscription. The
     Stage adds the facade edge to `billing` in `.importlinter`; it extends the map of ADR 0.0.0034
     and makes no cycle, since `billing` reads only `identity`.
6. **If the subscription cannot be read, the write goes through** and the error is logged. Refusing
   would stop every restaurant that pays because of a defect of ours; the cost of the opposite is a
   suspended restaurant writing for a while. This is a commercial restriction: authentication,
   permission and tenant isolation still run after it, and stay fail-closed.
7. **No cache.** One read by primary key per write: the restaurant that pays writes on the next
   request. Reads cost nothing.
8. **The answer is 403 with a code**: `{"type": "billing_error", "code": "subscription_read_only"}`,
   for every role, without dates or amounts. The notice before that is for the owner, in
   `GET /subscription`: `read_only` and `read_only_from`, the day it becomes read-only, both
   `false`/`null` while the blocking is off. Before refusing, the gate reads the account again: a
   disabled one gets the 401 that ends its session, and learns nothing
   ([ADR 0.0.0036](./0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) §6).

```
[decision:C] write-gate-place — where is the rule applied so that a new route is born covered?
Escolha: dependency on the inclusion of every feature router · Alternativas: ASGI middleware; a check in each AccessGuard; a check in each use case · Degrau (C): 1
Base: LAYOUT §7 and `app.py` (shared registers what the composition root built, without knowing features) · issue #368 "Aplicado num ponto só, por método HTTP" · measured: FastAPI 0.139.0 runs it before the route's own dependencies, with the matched route in the scope
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: a malformed JSON body is refused before any dependency, now in §2; decision-reviewer: the 401 of a disabled account and the routes of 12.4 and 13.5 were missing, now in §8 and §5)
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:E] refusal-status — which status tells the screen that the restaurant only reads?
Escolha: 403 with its own code · Alternativas: 402; 409; 423 · Degrau (C): —
Base: RFC 9110 §15.5.4 "a request might be forbidden for reasons unrelated to the credentials." · RFC 9110 §15.5.3 "The 402 (Payment Required) status code is reserved for future use."
Verificado: sustenta (evidence-verifier, 2026-12-28)
Configuração candidata: nenhuma · Reversível: não (public contract)
```

## Alternatives considered

- **ASGI middleware** — rejected: the matched route does not exist yet when it runs, and the blocking
  database read would need its own thread handling.
- **The check in each bounded context's `AccessGuard`** — rejected: ten places, and a route that
  forgets it is silent.
- **Cache of the state for some minutes** — rejected: whoever pays would wait, for a gain of one
  indexed read per write.
- **Fail closed** — rejected in §6.
- **Do nothing** — rejected: suspension would have no effect when charging starts.

## Consequences

- Cost, measured on 2026-12-28 on a busy development machine (Postgres 16 in Docker, 5,000
  subscriptions): one query per write, by index (0.1 ms in the database); the whole gate took 4.5 ms
  at the median and 6 to 15 ms at p95, almost all of it the round trip and the connection check.
- **The frontend comes before turning it on.** Today it shows every 403 as "Você não tem permissão
  para esta ação." and drops the code from the message; it has to recognise `subscription_read_only`.
- The cut happens at midnight in São Paulo, possibly during service: open tables cannot be closed
  and deliveries under way cannot be completed. A suspended restaurant also cannot remove access
  (deactivate an account, terminate an employee, unlink a login). `OPEN_WRITES` is where to open
  these, if the owner wants to; both are in the PR as questions.
- Someone without permission in a suspended restaurant sees the read-only answer, not "no permission".
- The manager, HR and employees learn about it on the first refused write; only the owner is warned.
- Commands outside HTTP (erasing the customer data after 90 days) are not affected, on purpose.
- Public writes depend on their own use case asking. The test forces the declaration, not the call:
  the Stage that adds the route tests the refusal.

## References

- Issue #368; `docs/domain/billing/subscription.md` §9; RFC 9110 §9.2.1, §15.5.3 and §15.5.4.
- [ADR 13.2.0001](./13_2_0001-billing-http-access-and-restaurant-directory.md),
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md).

## Nota — o entregador do suspenso encerra o que já está na rua

**2026-12-29 — Stage 12.4, issue #407 ([ADR 12.4.0001](./12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md) §5).**
`PUT /courier-run/stops/{delivery_id}/outcome` entra em `OPEN_WRITES` pela primeira saída do §5: tem de
funcionar para o suspenso, e por isso não pergunta a billing. Só alcança parada de saída já em rota, e o
suspenso não consegue pôr outra em rota nem gerar link. A equipe segue sem poder encerrar entrega, como
em §Consequences. Nota *append-only*; o corpo acima não foi editado.
