---
title: ADR 7.4.0002 — One unit-scoped permission for attendance, and timeclock reads identity, staff and scheduling through their facades
description: Architecture Decision Record
when-use: Reference before giving another role access to attendance, before changing who links a clock person to an employee, before exposing more of the schedule to timeclock, or when adding a read edge between bounded contexts
keywords: [adr, timeclock, attendance, rbac, permission, facade, bc-independence, scheduling, staff, identity]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.4.0002
decision: 'A new unit-scoped permission manage_attendance, held by owner, manager and HR, covers the report and the synchronization; linking clock people requires manage_staff and tolerances require manage_tenant; timeclock reads its neighbours through three named edges, including a new ScheduleReadFacade that exposes only planned assignments and day cutoffs.'
context_stage: 7.4-timeclock-delivery
bounded_context: timeclock
---

# ADR 7.4.0002 — Who does what in attendance, and what timeclock reads from its neighbours

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 7.4, issue #357). The audience comes from `attendance.md` §7; the names
of the permissions were left open there and are closed here. The edges follow accepted ADRs.

## Context

- `attendance.md` §7: owner, manager and HR see the report and synchronize, per unit; whoever manages
  the staff records links people; the owner changes the tolerances.
- The report crosses four sources: punches (ours), the current schedule, the employee names and the
  time zone of the unit. The last three belong to other bounded contexts.
- The people list of RHiD belongs to the company, not to the unit.

## Decision

1. **`manage_attendance`, per unit, for owner, manager and HR**: read the report and synchronize. One
   permission, because the two sets of roles are equal.
2. **Linking, unlinking and listing clock people use `manage_staff`**, already held by the same three
   roles: it is staff administration, and splitting the two later will not touch this BC.
3. **Tolerances use `manage_tenant`** (owner), for reading and writing. The report carries the
   tolerances it applied, so nobody else needs to read the setting.
4. Employee and platform admin hold none of it. HR holds what the manager holds here, so
   `GRANTABLE_WITHOUT_HOLDING` does not change.
5. **The people list shows only who has already punched in that unit.** Names from RHiD are read live,
   shown and not stored. *(2026-12-28, Stage 7.5: amended by
   [ADR 7.5.0002](./7_5_0002-the-owner-links-clock-people-before-their-first-punch.md); the owner can
   also ask for who never punched.)*
6. **Three read edges**, one adapter package per neighbour, each a named pair in `bc-independence`
   ([ADR 3.5.0001](./3_5_0001-cross-bc-facade-and-gateway-edge.md)): `identity` (access decision and unit time zone), `staff` (name and whether active) and
   `scheduling`.
7. **`ScheduleReadFacade` is new in scheduling** and has one method, `list_planned_days`: assignments
   with ids, operational day, start, end, break and planned minutes, plus the cutoff of each day. No
   demand, gap, exception mark, audit trail or version. As every facade, it takes and returns
   primitives, does not authorize and does not cross units.
8. **Unknown is never absence.** A scheduled employee with no link has unknown coverage and shows as
   `pending`, flagged as not linked.

## Alternatives considered

- `view_attendance` and `manage_attendance` — rejected for now: same roles. Split when a role needs
  only to read.
- `manage_attendance` for linking too — rejected: the link writes who an employee is, which is what
  `manage_staff` already governs.
- Showing the whole RHiD list to the owner only — rejected: the pilot's manager could not link the
  team, and the filter in §5 already keeps other units out.
- Reading the tables of scheduling directly — rejected: [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) and the facade rule.
- Do nothing (reuse `view_schedule`) — rejected: seeing the plan is not seeing who was late.

## Consequences

- Someone who never punched cannot be linked in advance: they appear after the first synchronization
  that brings a punch of theirs. *(Since Stage 7.5 the owner can, ADR 7.5.0002.)*
- A platform admin acting as owner through [ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md) has the owner's access here too.
- A fourth consumer of scheduling should extend this facade by decision, field by field.

## References

- Issue #357; `docs/domain/timeclock/attendance.md` §3.3, §5 and §7;
  `docs/domain/scheduling/shift-scheduling.md` §3.10.3.
