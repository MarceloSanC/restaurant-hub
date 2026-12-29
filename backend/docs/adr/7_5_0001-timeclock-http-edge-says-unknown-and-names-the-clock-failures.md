---
title: ADR 7.5.0001 — The timeclock HTTP edge sends unknown as null, names every clock failure, and addresses a link by the employee
description: Architecture Decision Record
when-use: Reference before changing the attendance, sync, clock-people or timeclock-settings contract, before mapping another external failure to HTTP, before changing how long a request waits for RHiD, or before adding automatic synchronization
keywords: [adr, timeclock, http, contract, attendance, covered-until, 502, 503, rhid, timeout, person-ref, clock-link, cpf]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.5.0001
decision: 'Unknown coverage and unknown hours leave as null fields that are always present; a clock that does not answer is 503 and one that answers something unusable, including a refused credential, is 502, each with its own code; the link is a sub-resource of the employee so the person reference never enters a URL; a sync call reads one page of 10000 lines and gives up on a dead clock in 41 seconds.'
context_stage: 7.5-timeclock-http
bounded_context: timeclock
---

# ADR 7.5.0001 — The HTTP edge of timeclock

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 7.5, issue #373). The acceptance criteria of the issue give §1, §3 and
§4; the rest is convention, reversible.

## Context

- The preview screen already assumes a contract (`frontend/src/shared/api/planned.ts`);
  `attendance.md` §9.1 lists where it does not hold.
- These are the first routes that call a third party while the user waits. Until now every status in
  an error map was 4xx, with one declared exception (the invitation e-mail, issue #170).
- `person_ref` is personal data (ADR 7.1.0001) and URLs end up in access logs.

## Decision

1. **Unknown is `null`, and the field is always there.** `covered_until: null` means "we do not know
   up to when", and then no row is `absent`. `worked_minutes: null` means unknown hours; zero only
   appears in `absent`. `last_sync_at` says nothing about coverage.
2. **Rows are flat, with the names the screen uses.** `planned_minutes` is 0 in `unscheduled`, where
   there is no plan. The report carries the period, the tolerances it applied, the clocks of the unit
   and how many people and punches have no owner.
3. **Clock failures have their own codes.** `time_record_source_unavailable` is 503: waiting may solve
   it. `time_record_source_credentials_refused` and `time_record_source_unexpected_answer` are 502:
   the request is right and only whoever runs the server can fix it. A clock the unit does not have
   is 404, `time_record_source_not_configured`. The report itself never calls the clock, so it stays
   up when RHiD is down.
4. **No CPF leaves.** People type the CPF as the registration number, or beside the name; the RHiD
   adapter removes anything shaped like one, and the person's own number without leading zeros, before
   it reaches the port. The person is recognized by name and registration.
5. **The link is `/units/{u}/employees/{e}/clock-link`** (POST and DELETE), like `login-link` of staff.
   The reference travels only in a body. An employee has at most one, so the address is enough to
   unlink. POST is idempotent for the same pair and 409 for a different one.
6. **A request waits for a dead clock 41 s at most** (two attempts of 20 s and a pause). A page is
   10000 lines, not the 50000 RHiD allows, to fit in that time; the caller repeats while `has_more`.
7. **A period goes up to 42 days** (`GetAttendanceUseCase`), as in the schedule calendar, and is not
   paged.
8. **Automatic synchronization stays out**, as the issue says. This closes what
   [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md) left to this Stage:
   no exclusion is recorded, and a scheduled job waits for the system actor of issue #75.

```
[decision:C] clock-failure-status — which status does a failure of the clock service get?
Escolha: 503 no answer, 502 unusable answer · Alternativas: 504 for the timeout; 409 or 422 for all; 500 · Degrau (C): 2
Base: RFC 9110 §15.6.3 "received an invalid response from an inbound server it accessed" · §15.6.4 "which will likely be alleviated after some delay"
Verificado: trecho lido na RFC em 2026-12-28; sem verificador independente (§4.2)
Configuração candidata: none · Reversível: sim (the client decides by code)
```

## Measured

One month, 50 people, 5 schedules, 7000 punches stored: 1500 rows, 687 kB of JSON (about 10 kB
gzipped, with repetitive data), 0.7 to 0.8 s on the development machine with other test suites
running. A week: 350 rows, 160 kB, 0.3 s.

## Alternatives considered

- `kind: unknown` beside a zero — rejected: whoever ignores it reads zero.
- `/clock-people/{person_ref}/link` — rejected: the reference would be in every access log.
- Synchronizing every clock of the unit until the end in one call — rejected: ADR 7.4.0001 §5, and
  the wait has no ceiling.
- Listing each bad line in the response — rejected: nobody edits the file; the count by reason is
  what the screen can say.
- Do nothing (keep the preview contract as it is) — rejected: `attendance.md` §9.1.

## Consequences

- The screen must loop on `has_more` and send which clock to read.
- The client's generic message for 5xx hides `detail`: the screen has to look at `code`.
- With several failures in sequence (login works, then each call times out) a sync may take two
  minutes. A proxy in front of the API needs a timeout above that, and should compress JSON (Stage
  6.2): the application does not.
- Someone whose name in RHiD is only the CPF shows up with no name.

## References

- Issue #373; `docs/domain/timeclock/attendance.md` §5, §7 and §9.1.
- [ADR 7.4.0001](./7_4_0001-clock-sources-come-from-server-configuration-and-records-are-kept-with-their-cursor.md),
  [ADR 7.4.0002](./7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md),
  [ADR 3.9.0001](./3_9_0001-error-roots-by-meaning-status-by-map.md),
  [ADR 4.5.0002](./4_5_0002-scheduling-error-map-and-refusal-bodies.md).
- FIELDING, R.; NOTTINGHAM, M.; RESCHKE, J. **RFC 9110: HTTP Semantics**. 2022.
  https://www.rfc-editor.org/rfc/rfc9110.txt
