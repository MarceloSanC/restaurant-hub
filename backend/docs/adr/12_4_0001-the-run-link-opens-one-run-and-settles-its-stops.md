---
title: ADR 12.4.0001 — Without a login, the run link shows the stops of one run and settles them, until the run closes
description: Architecture Decision Record
when-use: Reference before letting the courier link reach anything else, before adding another route without login, before changing what a repeated outcome answers, or before changing what a suspended restaurant can close
keywords: [adr, delivery, courier, link, token, fingerprint, public-route, rate-limit, idempotency, no-store, suspended, personal-data, security]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 12.4.0001
decision: 'Whoever assembles a run generates one link for it: 256 random bits, stored only as a SHA-256 fingerprint and sent back in the Courier-Token header. It opens two routes, the stops of that run and the outcome of one stop, for the courier the run has now, until the run finishes or is cancelled or the link is replaced or revoked; every link that opens nothing gets the same 404. Repeating the recorded outcome answers the same, also after the last one closed the run. The stop records whether the team or the link settled it, and a suspended restaurant can still finish through the link what is already on the street.'
context_stage: 12.4-courier-link
bounded_context: delivery
---

# ADR 12.4.0001 — The courier's link, without a login

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (Stage 12.4, issue #407). The link without a login, its end with the run, the
digest and the uniform refusal come from the owner and the issue. §3, §5, the numbers of §6 and the
fields of §2 were applied as the recommended option, are reversible, and are listed in the PR.

## Context

- The courier has no account ([ADR 12.2.0001](./12_2_0001-one-unit-permission-and-the-unit-calendar-day.md)),
  and the outcome of each stop is known at the customer's door.
- [ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)
  has the form of a route without a login. Two things differ here: the link shows the name, address and
  phone of customers, and it is given to one person instead of printed on a table.
- `settle_stop` (ADR 12.3.0001 §7) settles a stop without authorizing; the caller authorizes.

## Decision

1. **The run comes from the link row, never from the request.** The value has 256 random bits, travels in
   the `Courier-Token` header, for the reason of ADR 11.4.0001 (`table-code-transport`), and is stored only as its SHA-256 fingerprint, as the sign-up link of
   [ADR 13.5.0001](./13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md). It is
   answered once, when generated; a lost link is replaced. A `CHECK` refuses anything that is not a digest.
2. **What it opens.** `GET /courier-run`: the stops in order, each with customer, amount, note, map link
   and outcome. `PUT /courier-run/stops/{delivery_id}/outcome`: delivered, or not delivered with a reason,
   only while the run is en route. No answer carries restaurant, unit, run or courier id, and the
   answer to an outcome carries no customer data.
3. **How long.** One link per run, for the courier the run has now: it dies when the run finishes or is
   cancelled, when it is replaced or revoked, and when the plan passes to another courier. It is checked
   on every request, with no job and no expiry column. An invented link gets the same 404
   (`courier_link_not_available`).
4. **One outcome, and repeating it is harmless.** The link and the team settle through the same
   `settle_stop`, and the row locks leave one winner. When it refuses, the use case reads the stop again:
   if it already has the outcome asked for, whoever recorded it, the answer is 200 with what is stored;
   another outcome is 409. The last outcome closes the run, so its repeat arrives at a closed run: only
   that exact repeat is answered; anything else gets the 404 of §3.
5. **A suspended restaurant finishes what is on the street.** The outcome route is in `OPEN_WRITES` and
   does not ask billing, unlike the order by table code
   ([ADR 13.4.0001](./13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md) §5). It cannot
   be used to keep operating: the team of a suspended restaurant cannot dispatch, assemble a run or
   generate a link. The team's own routes stay blocked, as before.
6. **Requests are counted per minute**: 600 per origin before the lookup, 60 per run after it, then 429 with
   `Retry-After`. The counter moves from `ordering` to `shared`, as ADR 11.4.0001 foresaw. The numbers are
   premises, not measurements, and live in the settings.
7. **The stop says through where it was settled**: `settled_by` is `team` or `courier_link`. The link is
   not an account, and no account is recorded for either.
8. **The module switch is not read.** Turning `delivery` off only hides the menu
   ([ADR 13.6.0001](./13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md) §4), and
   here nothing is public until someone with `manage_deliveries` generates a link.

The two use cases are named exceptions to "authorize your own target first": their first statement is
`CourierAccess.admit`. Tests list them, and the two routes, by exact name.

```
[decision:C] settled-run-repeat — what does the repeat of the last outcome get, if the link expired with it?
Escolha: 200 with the stored outcome, only for the exact repeat, without customer data · Alternativas: 404 (the phone that lost the answer would tell the courier that it failed); keep the link open for some minutes (customer data would go on coming out) · Degrau (C): —
Base: issue #407 "repetir o mesmo envio não duplica nem falha" and "Encerrada a saída, os dados do cliente deixam de sair pelo link"
Verificado: não verificado (§4.2) — the base is the issue, read in this session
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] suspended-courier — can the link of a suspended restaurant settle a stop?
Escolha: yes, through OPEN_WRITES with the reason · Alternativas: refuse, as the order by table code (the customer paid and the delivery would stay en route until the restaurant pays); open the team's routes too (changes ADR 13.4.0001 §1, which is the owner's) · Degrau (C): 1
Base: ADR 13.4.0001 §5, first way out ("it must work for a suspended restaurant … state why")
Verificado: não verificado (§4.2) — the base is this repository, read in this session
Configuração candidata: nenhuma · Reversível: sim (one line and one question to billing)
```

## Alternatives considered

- **The value in the URL path** — rejected: the server logs it (ADR 11.4.0001).
- **A code typed by the courier** — rejected: short enough to type is short enough to guess.
- **A link per courier, for all of their runs** — rejected: it would not expire with the run.
- **Do nothing** — rejected: the team would keep learning the outcome by phone.

## Consequences

- **Residual risk:** whoever receives the forwarded link sees the customers of that run and may settle its
  stops while it is open. Replacing or revoking it ends that on the next request. A run nobody closes
  keeps its link open, up to the 90 days of
  [ADR 12.1.0002](./12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md) for the customer data.
- Whoever holds the link of a finished run can confirm an outcome by guessing it. It tells nothing about
  the customer.
- The settled stops stay visible until the run closes, so the courier can check them.
- The frontend has to carry the value in the fragment (`#`) of the address, or the proxy that serves the
  page logs it. The backend returns only the value, not the address.
- A wrong outcome cannot be undone through the link either (ADR 12.3.0001).
- The limits of ADR 11.4.0001 on the counter hold here: one process, and `FORWARDED_ALLOW_IPS` behind a proxy.
- The migration marks the outcomes already recorded as `team`.

## References

- Issue #407; `docs/domain/delivery/own-deliveries.md` §9.
- [ADR 0.0.0005](./0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md),
  [ADR 12.3.0001](./12_3_0001-a-run-copies-the-outcome-the-delivery-decided.md).

## Nota — o link que não vale tem limite próprio

**2026-12-29 — issue #440.** Muda §6, pela razão da nota de mesma data do
[ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md): a rede
da operadora é uma origem só para muitos celulares. O link que não abre nada conta em `refused:<origem>`, 60 por
minuto (`COURIER_LINK_REFUSED_LIMIT`); o que abre conta na saída e, depois, na origem. O link é procurado mesmo
com o limite das recusas esgotado; contra acertar um, a defesa são os 256 bits dele. Nota *append-only*; o corpo
acima não foi editado.
