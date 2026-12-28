---
title: ADR 7.2.0001 — Attendance is a pure function over absolute instants, fed by effective punches and a planned-shift type of its own
description: Architecture Decision Record
when-use: Reference before changing what the attendance reconciliation receives or returns, before storing its result, before adding punch corrections, before converting punches to local time ahead of the domain, or when Stage 7.4 builds the input
keywords: [adr, timeclock, attendance, reconciliation, timezone, dst, planned-shift, cutoff, effective-punches, handover]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.2.0001
decision: 'timeclock reconciles one employee at a time with a pure function that takes the planned shifts in the unit wall clock (own type, no scheduling import), the effective punches as absolute instants, the cutoff per day, the unit zone, the tolerances and covered_until; all arithmetic runs on instants and only the output returns to the wall clock; nothing is stored as a result.'
context_stage: 7.2-timeclock-domain
bounded_context: timeclock
---

# ADR 7.2.0001 — Attendance is computed on instants from effective punches

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 7.2, issue #338), on convention. The rules of pairing and status are
in `attendance.md` §4 and §5; this ADR records the shape of the code that applies them.

## Context

Stage 7.1 wrote the rules and said the domain would receive punches already in local, naive time.
A punch is an absolute instant (ADR 7.1.0001 §Decision 5) and the schedule is wall clock (ADR
4.1.0007). When a zone changes its offset, the wall clock repeats or skips an hour: two punches of the
repeated hour swap order, which breaks a pairing that depends only on order, and a night shift gains or
loses an hour. Brazil has no daylight-saving time today, but the zone belongs to the unit and may be
any IANA key (ADR 4.1.0005 §Decision 5). Stage 7.4 also needs to know what to read, and two questions
to the owner are open (`attendance.md` §10, P1 and P2).

## Decision

1. **One pure function**, `reconcile(ReconciliationInput) -> AttendanceReport`, per employee and range
   of operational days. No clock: "how far we know" arrives as `covered_until`.
2. **Instants inside, wall clock at the edges.** Punches must carry an offset. Planned shifts and
   cutoffs are converted with the unit's zone; a repeated wall-clock time means its first pass, a
   skipped one moves forward by the gap (PEP 495, `fold=0`). Worked minutes are elapsed time.
3. **`PlannedShift` is timeclock's own type.** timeclock imports no other context; Stage 7.4
   maps from a scheduling facade.
4. **The cutoff comes per day** (`DayCutoffs`), not inside the shift: the day window also needs it on a
   day the person does not work.
5. **The function takes effective punches, not `TimeRecord`.** In v1 every punch is effective, because
   corrections are made in RHiD only (P1, recommended answer). If the owner chooses to correct here, only
   the code that builds the list changes.
6. **Defaults in one place**: `ToleranceConfig.default()`, 5 and 5 minutes.
7. **Less than 5 minutes past a handover is not presence** in the neighbour shift. The rule was missing in
   the domain doc: leaving at 15:03 and missing the 15:00 shift read as present with an early leave.

```
[decision:C] D-INSTANTS — em que tempo a conciliação faz a conta
Escolha: instantes, com a escala convertida pelo fuso da unidade · Alternativas: relógio local ingênuo; relógio local com fold · Degrau (C): 1
Base: ADR 4.1.0005 §Decision 3 "conversion to an absolute instant happens only when a consumer needs one, using the unit's timezone read from identity"
Verificado: não verificado (§4.2) — lido na fonte pelo autor; sem port, schema, API nem regra de acesso
Configuração candidata: nenhuma · Reversível: sim (nada é gravado como resultado)
```

## Alternatives considered

- Naive local punches — rejected: wrong order and wrong hours on the two nights of an offset change.
- Reuse scheduling's `TimeRange` — rejected: crosses the `bc-independence` contract.
- Pass `TimeRecord` to the function — rejected: it would need source and sequence for nothing, and a
  future correction would have to forge a record.
- Store the computed rows — rejected: a late punch, a new link, a schedule fix or a new tolerance changes
  the past (`attendance.md` §3.1, §5.3).
- Do nothing — rejected: Step 7 is this comparison.

## Consequences

- Stage 7.4 reads the schedule with one extra day on each side and the punches with two; a shorter read
  gives a wrong first or last day and the function cannot detect it.
- On the night the clock goes back, worked minutes exceed planned minutes by one hour. That is what
  happened, and the report does not explain it.
- Uniqueness of a punch and of a link is a rule over the stored set: Stage 7.4 enforces it.
- Known limits stay declared in `attendance.md` §5.5.

## References

- Issue #338; `docs/domain/timeclock/attendance.md`; PEP 495.
- ADRs 4.1.0005, 4.1.0007, 4.1.0009, 7.1.0001.
