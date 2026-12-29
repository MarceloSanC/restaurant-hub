---
title: ADR 7.5.0002 — The owner can see and link clock people who never punched in the unit
description: Architecture Decision Record
when-use: Reference before showing more of the RHiD people list to managers or HR, before changing who links a clock person, or when a source starts serving more than one unit
keywords: [adr, timeclock, clock-people, link, rbac, owner, manage-tenant, rhid, people-list]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.5.0002
decision: 'On explicit request, whoever holds manage_tenant also sees and links people who are registered in the clock and never punched in the unit; everyone else keeps seeing only who punched there or is already linked to an employee of the unit.'
context_stage: 7.5-timeclock-http
bounded_context: timeclock
---

# ADR 7.5.0002 — Linking someone before the first punch

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 7.5, issue #373), by convention. Amends decision 5 of
[ADR 7.4.0002](./7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md).

## Context

- Since Stage 7.4 only someone with a stored punch in the unit could be linked. A scheduled employee
  with no link is `pending`, so **a new hire who never shows up never appears as absent**.
- `TimeRecordSource.list_people` already returns everyone registered in the clock, with the same
  `person_ref` as the punches (law L-TR6). Nothing new is needed from the source.
- That list belongs to the company. A manager must not read the names of another unit's team
  (`attendance.md` §3.3, which already reserved this list for the owner).

## Decision

1. `GET /units/{u}/clock-people?include_never_punched=true` and `before_first_punch: true` in the link
   body require `manage_tenant` **besides** `manage_staff`. Both are explicit, so the authorization
   stays the first thing that happens and does not depend on what was found.
2. Without them nothing changes: a person who never punched is `clock_person_not_found`.
3. When linking, the clock is read only if the stored punches do not have the person: the usual case
   does not depend on RHiD being up.
4. Whoever is linked to an employee of the unit is listed to all who manage its staff, punched or
   not: the link already says they belong there. `has_punched` tells the two apart.

```
[decision:C] link-before-punch — who may link someone who never punched in the unit?
Escolha: owner only, on request · Alternativas: nobody (7.4); everyone who manages staff · Degrau (C): 1
Base: attendance.md §3.3 (the company list is the owner's) · ADR 7.4.0002 §5 (units do not see each other's team)
Verificado: não verificado (§4.2) — nothing persisted changes shape
Configuração candidata: allow the manager when the restaurant has one unit · Reversível: sim
```

## Alternatives considered

- Give managers the full list when the restaurant has a single unit — not now: the rule would change
  by itself the day a second unit is created.
- Infer the case and authorize later — rejected: ADR 0.0.0020 wants the target authorized first.
- Do nothing — rejected: the absence of a new hire would stay invisible.

## Consequences

- A manager who hires someone asks the owner to link them, or waits for the first punch.
- The names of people of other units are shown to the owner, who already reaches all units.

## References

- Issue #373; `docs/domain/timeclock/attendance.md` §3.3 and §7;
  [ADR 7.1.0001](./7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md) §7.
