---
title: ADR 7.4.0001 — Clock sources come from server configuration, and records are stored together with their cursor
description: Architecture Decision Record
when-use: Reference before moving the RHiD credential to the database, before adding a clock source, before changing how punches are imported or how long they are kept, or when adding automatic synchronization
keywords: [adr, timeclock, rhid, credential, secret, configuration, cursor, nsr, idempotency, retention, lgpd, cpf]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 7.4.0001
decision: 'The clock sources of each unit, with the RHiD credential, are declared in server configuration behind a ClockSourceCatalog port; punches, cursor and coverage are written in one transaction under a lock on the source row, unique by tenant, source and NSR; punches older than five years are not imported.'
context_stage: 7.4-timeclock-delivery
bounded_context: timeclock
---

# ADR 7.4.0001 — Where the clock sources live and how punches are stored

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 7.4, issue #357). That the credential comes from server configuration
in this Stage is given by the task. The five-year retention is question P2 of `attendance.md` §10,
applied as the recommended option until the owner answers.

## Context

- [ADR 7.1.0001](./7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md) requires the credential to be resolved from the tenant of the source, and never to be a
  table column in clear. It is a third party's password: we must be able to read it back, so a hash
  does not serve.
- Encrypting it in our database needs a key, its rotation and a screen for the owner to type the
  password. The pilot is one restaurant with one clock.
- The same NSR can arrive twice (two clicks, a retry after a timeout), and `covered_until` decides
  whether someone was absent, so it cannot move without the punches it speaks for.

## Decision

1. **`TIMECLOCK_SOURCES`** (JSON) declares each source: tenant, unit, stable `source_id`, name, RHiD
   operator, equipment and route. **`TIMECLOCK_PERSON_KEY`** is the secret of `person_ref`. Both are
   secret types, kept out of `repr` and of validation errors. Boot fails when a source is declared
   without the key, when a `source_id` repeats in a restaurant, or when one device serves two
   sources of it. With no source the application starts normally.
2. **Use cases see only `ClockSourceCatalog`**: id and name of the sources of a unit. The credential
   leaves the configuration only towards the RHiD adapter.
3. **Path to one credential per restaurant**: a `clock_source_credentials` table in timeclock, with
   the password encrypted by a server key (authenticated encryption, key id beside the value for
   rotation), written by a use case of the owner that tests the login before saving and never returns
   the password. A Postgres adapter then implements the same two things the configuration object
   does today, `ClockSourceCatalog` and the `resolve` function of the RHiD adapter. No use case,
   table of this Stage or `source_id` changes.
4. **`clock_sources` keeps only what was learned by reading**: unit, cursor, coverage and last sync. It
   is born on the first synchronization.
5. **One call reads one page and writes it in one transaction**, with the source row locked: punches,
   cursor and coverage together. The network call happens before the transaction. `has_more` tells the
   caller to call again; what was already read stays.
6. **The first content wins.** The key is `(tenant_id, source_id, sequence)`; different content under a
   stored key is counted and logged with no personal data. Cursor and coverage never go back, and an
   unknown coverage does not erase a known one.
7. **A source belongs to one unit for good.** Importing it for another unit is refused: moving a clock
   means declaring a new `source_id`.
8. **Retention is five years.** What is already older is not stored, and the cursor passes over it. So
   nothing expires before five years from the first import, and the purge routine can wait.
9. **The CPF has two barriers after the adapter**: the entity refuses an eleven-digit `person_ref`
   without repeating it, and so does a `CHECK` in both tables.

```
[decision:C] sync-page — how much does one synchronization read?
Escolha: one page per call, the caller repeats while has_more · Alternativas: loop until the end inside the use case · Degrau (C): 1
Base: check_layout rule 10 (a write in a loop needs a unit of work, and one transaction for the whole file would hold a lock across network calls)
Verificado: não verificado (§4.2) — internal shape, nothing persisted depends on it
Configuração candidata: page size · Reversível: sim
```

## Alternatives considered

- Encrypted column now — rejected: key management and an owner screen for one pilot restaurant; §3
  gets there without rework.
- Credential in a table in clear — rejected by ADR 7.1.0001.
- `ON CONFLICT DO NOTHING` without reading what is stored — rejected: a divergence would be silent.
- Do nothing (keep reading the clock on every report) — rejected: slow, and the report would stop when
  RHiD is down.

## Consequences

- Adding or changing a clock is a server operation with a restart, done by us.
- Changing `TIMECLOCK_PERSON_KEY` breaks the links between old and new punches; the way back is
  re-reading the file (ADR 7.1.0001, decision 6), and no routine for it exists yet.
- The purge of expired punches is still to be written, before the fifth year of the first import.
- **Automatic synchronization does not exist**: the command requires a human actor. It waits for the
  system actor of issue #75.

## References

- Issue #357, issue #75; `docs/domain/timeclock/attendance.md` §3, §7 and §10.
- [ADR 3.3.0002](./3_3_0002-no-cross-bounded-context-foreign-keys.md) (no foreign key across bounded contexts).
