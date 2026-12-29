---
title: ADR 8.1.0001 — The hub stores nothing, reads four neighbours through their facades, and shows the unknown as null
description: Architecture Decision Record
when-use: Reference before storing or caching anything in the hub, before exposing more of scheduling or timeclock to it, before changing how a panel treats a day without a schedule or a clock that was not read, or when the hub gets slow
keywords: [adr, hub, read-model, facade, bc-independence, attendance, scheduling, staff, unknown, null, performance]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 8.1.0001
decision: 'The hub is a bounded context without tables: it computes the panels on each request from identity, staff, scheduling and timeclock, one named import pair each; timeclock gets an AttendanceReadFacade over GetAttendanceUseCase that receives the actor; ScheduleReadFacade gets a second method with demanded slots; what is not known is null and leaves the comparison together with its planned minutes.'
context_stage: 8.1-hub-read-models
bounded_context: hub
---

# ADR 8.1.0001 — The hub stores nothing and reads four neighbours

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 8.1, issue #399). Unknown is never zero, and the planned × actual is
not computed twice: both given by the issue and its brief.

## Context

- Every number of the hub already exists somewhere: hours of an allocation in `scheduling`, contracted
  hours in `staff`, planned × actual in `timeclock`
  ([ADR 7.2.0001](./7_2_0001-attendance-is-computed-on-instants-from-effective-punches.md)).
- Saving a schedule is publishing it, and schedules, links and punches are corrected afterwards: a
  stored panel would have to follow all of them.
- Read facades do not authorize ([ADR 7.4.0002](./7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md)),
  but the reconciliation lives inside a use case that does.

## Decision

1. **New module `hub`, with no table and no migration.** Panels are computed on each request, one unit
   at a time, up to 42 days, the limit of timeclock.
2. **Four read edges** (`identity`, `staff`, `scheduling`, `timeclock`), one import pair per gateway in
   `bc-independence`. Nobody reads the hub.
3. **`AttendanceReadFacade` delegates to `GetAttendanceUseCase` and takes the actor.** The hub request
   is authorized twice, with `view_hub` and with `manage_attendance`; a test keeps every role that has
   the first holding the second. It exposes day, status and minutes: no punch time, no clock person.
4. **`ScheduleReadFacade.list_staffed_days`** gives demanded slots with who fills them, and which days
   have a schedule. It is a second method: timeclock still does not see demand.
5. **Unknown is `null`.** A day without a schedule has null coverage and hours. A shift whose hours are
   not known leaves both the worked sum and the planned sum compared with it, and is counted.
6. **Contracted hours are proportional to the days with a schedule**, null when there is none.

```
[decision:C] contracted-base — over which days is the weekly load spread?
Escolha: days with a schedule · Alternativas: every day of the period (the weeks still to be planned make everyone look idle); no contracted number · Degrau (C): 1
Base: issue #399 "semana sem publicar aparece como desconhecido"
Verificado: sustenta — project sources only (issue #399)
Configuração candidata: none · Reversível: sim (nothing is stored)
```

## Alternatives considered

- Tables updated by events — rejected: there is no event bus, and every correction would need one.
- A facade without authorization over a use case split in two — rejected now: it changes a use case
  another session is editing, to save one permission check per unit.
- The hub reading punches and reconciling — rejected: two copies of the same rule.
- Do nothing (the SPA composes the panels) — rejected: a month of five units would be dozens of calls.

## Consequences

- **Measured** with Postgres, October 2026, two shifts and four punches a day per person, median of 8
  requests on a development machine under load: 5 units and 50 people, **1.3 s**; 5 units and 250
  people, 6.6 s; one unit of 50, 1.3 s. About 70% of the time is the attendance report.
- Each schedule is read twice per request, once by the hub and once by timeclock. If the panels get
  slow, that is the first thing to remove; then the duplicate check of the `Schedule` entity, which is
  quadratic. Only after that, storing.
- The numbers follow today's schedule and today's links, not those of the day.
- An error of a neighbour comes out with the neighbour's type (`unit_timezone_unavailable`, 409), and
  one unit with it blocks the General Unit.

## References

- Issue #399; `docs/domain/hub/panels.md`; `docs/domain/timeclock/attendance.md` §9.1.
- [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md),
  [ADR 3.5.0001](./3_5_0001-cross-bc-facade-and-gateway-edge.md),
  [ADR 8.2.0001](./8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md).
