---
title: ADR 0.0.0043 — A staff record that a schedule or the clock still cites is not deleted
description: Architecture Decision Record
when-use: Reference before letting a new module store the id of an employee or of a job function, before wiring a facade that staff reads, before closing the window between the check and the delete, or before building a repair for a missing staff record
keywords: [adr, staff, scheduling, timeclock, reverse-port, employee-in-use, job-function-in-use, guarded-delete, facade, race, issue-194]
status: accepted
created_at: 2026-12-29
updated_at: 2026-12-29
adr_id: 0.0.0043
decision: Staff declares EmployeeReferences and JobFunctionReferences and asks them before deleting; one adapter per neighbour answers over a usage facade that does not depend on staff and is wired before it; the window between the check and the delete is accepted, and no repair is built
context_stage: issue-194-guard-staff-removal
bounded_context: transversal
---

# ADR 0.0.0043 — A staff record that another module cites is not deleted

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-29 (issue #194). It builds the port that
[ADR 4.1.0006](./4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md) decided and
that Stage 4.4 left out. The forks below were closed by convention.

## Context

- Schedules and clock links store the id of an employee as plain text, with no foreign key
  ([ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md)). Deleting an allocated employee made
  the schedule and its neighbours refuse every read and edit with `MissingStaffRecordsError`
  ([ADR 4.3.0003](./4_3_0003-staff-read-port-by-unit-and-fail-closed-evaluation-input.md) §3), with no way out
  on the screen. Deleting a demanded job function left the demand without a name.
- Scheduling and timeclock already read staff, so a facade built with either module would need staff first.

## Decision

1. **Two ports in staff**, `EmployeeReferences` and `JobFunctionReferences`, because the clock only knows the
   employee. The answer is yes or no: whoever deletes may not reach the unit where the function is used.
   `delete_employee` refuses with `EmployeeInUseError` and `delete_job_function` with `JobFunctionInUseError`,
   both 409. The check is the last step before the delete, after existence and after the login guard.
2. **One adapter per neighbour**, in `staff/adapters/out/<module>/`, over that module's facade. A module that
   starts to store the id of an employee adds its adapter to the tuple of `delete_employee`.
3. **A usage facade does not depend on staff.** `ScheduleUsageFacade` and `ClockLinkUsageFacade` sit on the
   repository of the owner only, and `composition/<module>.py` builds them in `wire_<module>_usage`, which
   runs before `wire_staff`. This extends the list of functions of
   [ADR 0.0.0042](./0_0_0042-each-bounded-context-is-wired-in-its-own-file.md) §1.
4. **What counts.** Any allocation and any demand stored in a schedule of any date, and the clock link. A
   punch does not: it stores the person of the clock, and reaches the employee only through the link. The
   change trail does not either: it cites removed allocations, and nothing reads it
   ([ADR 4.4.0002](./4_4_0002-audit-trail-one-row-per-change.md)).
5. **Restricting the units of a function has no guard.** The schedule that asks for it still opens, with the
   name, and marks the demand ([ADR 4.3.0005](./4_3_0005-demand-accepts-only-functions-enabled-in-the-unit.md),
   D1).
6. **No index.** Measured on PostgreSQL with 40 units and two years of schedules (524 thousand allocations and
   349 thousand demands): the worst case, a record that nobody cites, takes 30 ms for the employee and 52 ms
   for the function, on an operation that is rare.

`[decision:C] race — close the window between the check and the delete?`
Escolha: accept it, declared · Alternativas: lock the staff row; one transaction across modules · Degrau 1
(rule already in the project).
Base: ADR 4.3.0003 §3 and [ADR 3.11.0002](./3_11_0002-employee-holds-only-functions-enabled-in-its-unit.md)
declare the same kind of window. A publication reads staff through the facade, on other connections, before
its own transaction opens, so a lock taken by the delete does not reach it. Closing it takes one transaction
over two modules, which ADR 4.1.0006 rejected.
Verificado: não verificado (§4.2) · Reversível: yes, nothing is stored.

`[decision:C] repair — build one for a record already missing?`
Escolha: no · Alternativas: a command that removes the orphan allocations · Degrau 1.
Base: there is no production, so there is no orphan to repair, and what to do with the shift of someone who
was deleted is a product question.
Verificado: não verificado (§4.2) · Reversível: yes.

## Alternatives considered

- Foreign key between modules — rejected by ADR 3.3.0002.
- Scheduling and timeclock implement the port of staff — rejected: the dependency would point from the owner
  of the data to whoever consumes it, against ADR 0.0.0034.
- Cascade the delete into the schedule — rejected: it would erase the history of a published schedule.
- Do nothing — rejected: one click makes a schedule unreadable.

## Consequences

- Staff imports the facade of two modules: two more pairs in `ignore_imports`, pinned by test.
- A new module that stores the id and forgets the adapter is not caught by any check.
- In the race, the publication wins the allocation and the delete wins the record: the schedule refuses, as
  before. The first case in production, or a transaction shared by two modules, reopens both decisions.
- Someone added to a schedule or linked to the clock by mistake has to leave it before being deleted.

## References

- Issue #194; [LAYOUT §6](../LAYOUT.md);
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md);
  [ADR 3.2.0006](./3_2_0006-employee-lifecycle-and-guarded-deletion.md).
