---
title: ADR 12.2.0001 — One unit-scoped permission covers couriers and deliveries, and the day of the list is the calendar day of the unit
description: Architecture Decision Record
when-use: Reference before giving another role access to deliveries, before splitting manage_deliveries, before changing what "today" means in the delivery list, or when another module needs the timezone of a unit
keywords: [adr, delivery, rbac, permission, access-guard, manager, hr, timezone, unit-day, identity-unit-facade, http]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 12.2.0001
decision: 'A new unit-scoped permission manage_deliveries, held by owner and manager, covers reading and writing couriers and deliveries and joins GRANTABLE_WITHOUT_HOLDING; the list of a day holds the deliveries typed in during that calendar day of the unit timezone, which delivery reads through the identity unit facade; every route is under /units/{unit_id}.'
context_stage: 12.2-delivery-http
bounded_context: delivery
---

# ADR 12.2.0001 — Access and day of the delivery routes

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 12.2, issue #355). The audience (owner, and manager in their units) and
"the day in the unit's timezone" are given by the issue. The calendar day, instead of a day that ends
at dawn, is the literal reading and is listed in the PR for the owner.

## Context

- Courier and delivery both belong to a unit; nothing here is shared by the whole restaurant.
- A manager must keep being created by HR, which does not hold this permission
  ([ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md) §3).
- The timezone belongs to the unit, in `identity`, and has had a read facade without a consumer since
  [ADR 4.1.0005](./4_1_0005-unit-timezone-owned-by-identity.md).
- `scheduling` has an operational day that ends at dawn, but it is a setting of `scheduling`, and
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) gives `delivery` no
  edge to it.

## Decision

1. **`manage_deliveries`, per unit, for owner and manager**, for reading and writing. It joins
   `GRANTABLE_WITHOUT_HOLDING`. The guard port of `delivery` has no restaurant-wide operation.
2. **Every route is under `/units/{unit_id}`.** State changes are sub-resources (`/dispatch`,
   `/completion`, `/failure`), as in `staff`. A courier or delivery of another unit is 404.
3. **The day is `[midnight, next midnight)` on the unit's clock**, converted to instants, over the
   instant of creation. Without `day`, it is today for the unit; the answer always says which day it is.
4. **`delivery` mounts `IdentityUnitFacade`**, through its own port, in the same named import pair as
   the access guard. It is the first consumer of that facade. A unit without a usable timezone (unknown,
   or a key this process does not have) answers 409 `unit_timezone_unavailable`, which the owner fixes
   by changing the timezone of the unit; the other routes keep working.
5. **The list is not paginated**: it is bounded by one unit and one day.
6. **Money travels as text** (`"45.90"`), like quantities ([ADR 3.6.0003](./3_6_0003-wire-representation-preserves-domain-guarantees.md)).

```
[decision:C] delivery-day — which deliveries are in the list of a day?
Escolha: typed in on that calendar day of the unit · Alternativas: day ending at the scheduling cutoff (needs an edge that ADR 0.0.0034 does not give); today plus everything still open (the same delivery in two lists) · Degrau (C): 1
Base: issue #355 "lista do dia no fuso da unidade" · ADR 4.1.0005 (the consumer converts the clock into instants)
Verificado: sustenta — project sources only; completeness by decision-reviewer, 2026-12-28
Configuração candidata: cutoff hour per restaurant · Reversível: sim (nothing about the day is stored)
```

## Alternatives considered

- `view_deliveries` and `manage_deliveries` — rejected for now: the same two roles would hold both.
- One route that receives the new status — rejected: each change needs different data (courier, reason).
- Storing the day in the delivery — rejected: a corrected timezone would leave old rows in the wrong day.
- Do nothing (reuse `manage_schedule` or `manage_unit`) — rejected: it would tie deliveries to a
  permission that means something else.

## Consequences

- Around midnight, an open delivery is in yesterday's list; the screen has to ask for it.
- **The day here is not the day of sales**: `pos` will count by the opening of the till shift (Stage
  10.2), so a delivery typed in at 0h30 is today here and yesterday there. Whoever adds the two (12.5,
  hub) has to choose one.
- Changing the timezone of a unit moves past deliveries between days near midnight.
- The courier link (12.4) needs its own authorization: this permission is for logins.

## References

- Issue #355; `docs/domain/delivery/own-deliveries.md` §5 and §6.
- [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md).

## Nota — a lista de hoje traz o que ficou aberto antes

**2026-12-29 — issue #440.** Muda §3 e a primeira frase de §Consequences ("Around midnight, an open delivery is
in yesterday's list; the screen has to ask for it"): quem atende depois da meia-noite perdia de vista a saída que
estava na rua. A resposta das duas listas, entregas e saídas, ganhou `open_from_previous_days` e
`open_from_previous_days_total`, preenchidos só quando o dia é o corrente da unidade. O dia de cada uma não muda,
e a lista de um dia passado continua a mesma.

- **À parte, e não misturado:** quem soma o dia continua somando só `deliveries` ou `runs`, e a objeção registrada
  em `delivery-day` (a mesma entrega em duas listas) fica visível para quem lê.
- **Sem prazo, com teto:** voltam as 50 mais recentes e o total de todas. Um corte por idade faria sumir em
  silêncio a esquecida há semanas; sem teto, ela encheria a lista. É por isso que §5 (sem paginação) continua.
- Sem migration: a leitura usa `ix_deliveries_unit_created` e `ix_delivery_runs_unit_created`. Se o histórico de
  uma unidade pesar, o próximo passo é um índice parcial em `finished_at IS NULL`.

Nota *append-only*; o corpo acima não foi editado.
