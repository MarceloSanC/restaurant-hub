---
title: ADR 11.4.0001 — Without a login, the table code names the restaurant and opens only the menu and the current service of that table
description: Architecture Decision Record
when-use: Reference before adding or changing a route without login, before letting a table code reach anything else, before putting the code in a URL, before running the API in more than one process or behind a proxy, or before keying another request by a client id
keywords: [adr, ordering, public-route, table-code, tenant, qr-code, idempotency, rate-limit, module-switch, no-store, deny-by-default, security]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
adr_id: 11.4.0001
decision: 'Three named routes under /table-ordering take no token: the current table code, sent in the Table-Code header, finds the table row, and the restaurant and unit come from that row. The code lets whoever holds it read the menu, order into the service staff opened and follow that service, until a manager rotates it, deactivates the table, or the owner turns the module off; every code that opens nothing gets the same 404. The order names the visit the customer saw and carries a request id, unique per service. Requests are counted per origin and per table, in the memory of the process.'
context_stage: 11.4-public-table-ordering
bounded_context: ordering
---

# ADR 11.4.0001 — Ordering by the table code, without a login

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 11.4, issue #385). The scope, the uniform refusal, the request limit and
the closed module come from the issue. The numbers of §6 and charging the current price (§5) were
applied as the recommended option, are reversible, and are listed in the PR for the owner.

## Context

- [ADR 0.0.0005](./0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md) takes the tenant
  from the token. The customer at the table has none, and these are the first routes that read and write
  a restaurant's data without one.
- The code is 128 random bits, unique in the whole system, replaceable, and stored in clear because it
  is printed ([ADR 11.1.0001](./11_1_0001-orders-hang-from-an-attendant-opened-service-and-never-change-their-items.md)
  §2). It is not a secret of one person: everybody at the table has it, and a photo keeps it.
- Neither identity nor `shared` has a request limiter to reuse.

## Decision

1. **The restaurant comes from the table row.** `find_by_code` is the only read of ordering without a
   tenant, and it is what yields the tenant and the unit; every later read uses that pair. No route
   takes restaurant, unit, table or order from the request. The code travels in the `Table-Code` header,
   never in the URL, which the server logs. The URL is then the same for every table, so what these routes
   answer, and every refusal of ordering, is `no-store`.
2. **What the code opens, and for how long.** The menu of the unit, always; placing an order and
   following the orders, only of the service that staff has open **now**. It lasts until the owner or a manager
   (`manage_tables`) rotates the code or deactivates the table. **Rotating** takes effect on the next request: the old code gets the 404
   of a code that never existed, the open service and its orders go on, and the customers scan again.
   Nonexistent, malformed, rotated, deactivated table and closed module get one constant answer.
3. **An order belongs to the visit the customer saw, once.** The answers carry `visit_id`, the id of the
   open service, and the order must send it back: a page left open by the previous party is refused (409)
   instead of charging the next one. The order also carries `request_id`, a UUID drawn on the phone,
   stored in `orders.request_key` under `UNIQUE (service_id, request_key)` and checked under the row lock
   of the service (ADR 11.2.0001). A repeat answers with the stored order, even if the item has sold out
   since, while the service is open; the same id with other items is refused (409).
4. **The module closes these routes.** Identity publishes `IdentityModuleFacade`, read on every request.
   It is a named exception to [ADR 13.6.0001](./13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md)
   §4: here no permission is left to check. The staff routes keep answering. The module starts off, so
   nothing is public until the owner turns it on, and **it stays off by default**: ADR 13.6.0001 has the
   Stage that ships a module's first screen turn it on for every restaurant that never chose, and for
   `ordering` that would open public routes nobody asked for.
5. **The server states name and price**, from the `catalog` facade, also for the orders staff place; both
   fields leave the two requests, and sending them is an error. The customer sees dishes, prices, notes,
   times and statuses, and no order id, author, account, unit or restaurant id.
6. **Requests are counted per minute**, in fixed windows: 1200 per origin before the lookup, so guessing
   codes spends it; 120 per table and 10 orders per table after it. Past the limit, 429 with
   `Retry-After`. The origin is the peer address of the connection, IPv6 by /64; the application reads no
   proxy header. The counter lives in memory, because the API runs in one process and the window is a
   minute: in Postgres, every poll of an open page would become a write. The three numbers are
   premises, not measurements, and live in the settings.
7. **The three use cases are named exceptions** to "authorize your own target first": their first
   statement is `TableAccess.admit`. Tests list them, and the three routes, by exact name.

```
[decision:E] table-code-transport — where does the request carry the code?
Escolha: header Table-Code · Alternativas: path segment; query string · Degrau (E): ASVS
Base: OWASP ASVS 5.0.0 14.2.1 "Verify that sensitive data is only sent to the server in the HTTP message body or header fields, and that the URL and query string do not contain sensitive information, such as an API key or session token." · uvicorn@0.51.0 protocols/http/h11_impl.py:482 and httptools_impl.py:484: the access log, on by default, writes the path and the query string
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: both protocol files, and "on by default"; that the code is sensitive data is this ADR's reading); decision-reviewer sem bloqueante
Configuração candidata: nenhuma · Reversível: sim (no client reads the routes yet)
```

```
[decision:E] table-answers-not-cached — may a cache keep these answers?
Escolha: Cache-Control: no-store on what the routes answer and on every refusal of ordering · Alternativas: Vary: Table-Code; nothing · Degrau (E): ASVS and RFC
Base: OWASP ASVS 5.0.0 14.3.2 "Verify that the application sets sufficient anti-caching HTTP response header fields (i.e., Cache-Control: no-store) so that sensitive data is not cached in browsers." · RFC 9110 §15.1 "Responses with status codes that are defined as heuristically cacheable (e.g., 200, 203, 204, 206, 300, 301, 308, 404, 405, 410, 414, and 501 in this specification) can be reused by a cache with heuristic expiration unless otherwise indicated by the method definition or explicit cache controls", from which we infer that the 404 needs the header too
Verificado: parcial→corrigido (evidence-verifier: the need on the 404 is an inference; decision-reviewer: the 422 of the request schema leaves without the header, it is constant and not cacheable by heuristic)
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:E] public-route-limit — is a limit needed, and how is it answered?
Escolha: per origin and per table, 429 with Retry-After · Alternativas: no limit; only per origin · Degrau (E): ASVS and RFC
Base: OWASP ASVS 5.0.0 2.4.1 "Verify that anti-automation controls are in place to protect against excessive calls to application functions that could lead to data exfiltration, garbage-data creation, quota exhaustion, rate-limit breaches, denial-of-service, or overuse of costly resources." · RFC 6585 §4 "The 429 status code indicates that the user has sent too many requests in a given amount of time"
Verificado: parcial→corrigido (evidence-verifier: 2.4.1 speaks of functions open to garbage data and exhaustion, not of public routes; ordering without a login is one)
Configuração candidata: the three numbers, already in the settings · Reversível: sim
```

```
[decision:C] table-limit-storage — where does the counter live?
Escolha: memory of the process, behind the RequestLimiter port · Alternativas: Postgres; Redis · Degrau (C): 5
Base: Dockerfile:110 (the runtime image) starts one uvicorn process, with no --workers · the port keeps the exchange to one adapter
Verificado: não verificado (§4.2) — a fact of this repository, read at that line; decision-reviewer confirmed it
Configuração candidata: a shared store, when a second process exists · Reversível: sim (one adapter)
```

```
[decision:C] order-request-key — how does a repeated send not become a second order?
Escolha: client UUID in the body, unique per service, compared by content · Alternativas: Idempotency-Key header with a stored response; refusing identical orders for some seconds · Degrau (C): 4
Base: [SEM-FONTE-PRIMÁRIA] · ADR 11.2.0001 (one row lock per service) gives the atomic check at no new lock · ADR 3.4.0005, Alternative C, calls the header the general form and rejects it for needing a table and an expiry job; a key kept in the order needs neither
Verificado: não verificado (§4.2) — no outside source to check; decision-reviewer sem bloqueante
Configuração candidata: the same key on the staff route · Reversível: sim (the column is nullable)
```

## Alternatives considered

- **A short-lived token exchanged for the code** — rejected for now: it adds a session to expire, and the
  code would still be what opens it. It is the form to take if a photo of the QR code becomes a problem.
- **Counting only per origin** — rejected: a restaurant's Wi-Fi is one address, so the number must be high,
  and one table could then flood the kitchen from several networks.
- **Do nothing** — rejected: the customer cannot order.

## Consequences

- **Residual risk:** whoever keeps a photo of the code can, while staff has that table open, see the
  orders of the party sitting there and order in their name. Rotating the code ends it, and only the
  owner and the manager can; whoever is on the floor cancels until delivery, or leaves the table closed.
- **Declared limit:** the price may change between the menu on the screen and the order. The current price
  is charged, and the answer shows it.
- **Declared limit:** behind a proxy without `FORWARDED_ALLOW_IPS`, every restaurant shares one origin
  count. The Stage that puts the API behind one (6.2) sets it. A second process doubles the limits.
- **Declared limit:** a flood that knows the code uses up the table's limit, and one device on the
  restaurant's Wi-Fi, without any code, uses up the origin's and stops every table there. Staff still
  take orders. A body refused by the request schema (422) is not counted; it tells nothing of any code.
- **Declared limit:** the note of an item is now free text of an anonymous customer and may carry a name
  or an allergy. It is kept with the order, with no expiry, and stays out of the `repr` and the logs.
- The limiter belongs to ordering. The second bounded context that needs one moves the port to `shared`.
- The QR code opens a web page. The screen Stage has to carry the code in the fragment (`#`), or the
  proxy that serves the page logs it.
- Staff-placed orders keep no request key: a repeated send there still places a second order.

## References

- Issue #385; roadmap Stage 11.4; `docs/domain/ordering/table-orders.md` §7.
- [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 11.2.0001](./11_2_0001-one-row-lock-per-table-and-service-and-a-partial-unique-index.md).
- OWASP. **Application Security Verification Standard 5.0.0**, 2.4.1, 14.2.1, 14.3.2.
- FIELDING, R.; NOTTINGHAM, M.; RESCHKE, J. **RFC 9110**: HTTP semantics. IETF, 2022. §15.1.
- NOTTINGHAM, M.; FIELDING, R. **RFC 6585**: additional HTTP status codes. IETF, 2012. §4.

## Nota — o restaurante suspenso não recebe pedido pela mesa

**2026-12-28 — issue #405 ([ADR 13.4.0001](./13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md)).**
No envio do pedido, `TableAccess.admit` pergunta a billing, pelo port `WritePermit`, se o restaurante
da mesa pode gravar. Se não pode, a resposta é 409 `table_ordering_paused`, com um texto que não fala
da assinatura. Cardápio e acompanhamento seguem abertos. Nota *append-only*; o corpo acima não foi
editado.

## Nota — o limitador mudou para `shared`

**2026-12-29 — Stage 12.4, issue #407 ([ADR 12.4.0001](./12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md)).**
O link do entregador é o segundo consumidor que §Consequences previa: `RequestLimiter`, o adapter em
memória e a função que diz qual endereço contar moram em `shared`. Cada bounded context tem a sua
contagem. O comportamento das rotas da mesa não mudou. Nota *append-only*; o corpo acima não foi editado.

## Nota — a chave do envio também no pedido da equipe

**2026-12-29 — issue #426.** A configuração candidata de `order-request-key` foi aplicada, e a última
frase de §Consequences ("Staff-placed orders keep no request key") deixou de valer. `POST
/units/{unit_id}/table-services/{service_id}/orders` aceita `request_id`, um UUID opcional, com a regra
de §3 e a mesma coluna: sem migration. Diferente da rota do cliente, a repetição é respondida também
depois de encerrado o atendimento, porque a pessoa da equipe endereça o atendimento, e não a visita
aberta agora. Sem a chave, o envio repetido ainda cria outro pedido. Nota *append-only*; o corpo acima
não foi editado.

## Nota — o código que não abre nada tem limite próprio

**2026-12-29 — issue #440.** Muda §6: a origem deixou de ser contada antes da busca. A requisição cujo código
não abre mesa nenhuma conta em `refused:<origem>`, 120 por minuto (`TABLE_ORDERING_REFUSED_LIMIT`); a que abre
conta na mesa e, depois, na origem. Esgotar um limite não gasta o outro. Deixa de valer, em §Consequences, que
um aparelho sem código para as mesas do restaurante.

- **A resposta não distingue mais do que antes.** Código inexistente, trocado, de mesa desativada ou de módulo
  desligado gastam a mesma contagem: 404 até o limite, 429 depois.
- **O que o limite não faz:** o código é procurado mesmo com o limite das recusas esgotado, porque só a busca
  diz se ele vale. Cada recusa custa então uma leitura por índice, e quem acertasse um código entraria. Contra
  acertar, a defesa é o tamanho do código (128 bits), e não a contagem.
- Alternativas rejeitadas: contar por código (cada código inventado criaria uma contagem) e atender, com o
  limite esgotado, só as mesas já vistas naquela origem (quem acabou de sentar não entraria).

Nota *append-only*; o corpo acima não foi editado.
