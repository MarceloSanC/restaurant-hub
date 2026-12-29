---
title: ADR 10.4.0001 — Scheduled syncs run as one command per module, reread the last closed week, and never replace a day sent by file
description: Architecture Decision Record
when-use: Reference before adding another command without a user, before changing which days the scheduled sales sync reads or what it may overwrite, before choosing the hosting scheduler (Stage 6.2), or when a scheduled sync fails
keywords: [adr, pos, timeclock, cli, scheduled-sync, system-actor, composition-root, exit-code, eyemobile, sales-file]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 10.4.0001
decision: 'restaurant_hub/cli.py runs sync-sales and sync-timeclock, each split in independent parts (one linked unit, one configured clock), each part under a system actor of its restaurant, with exit code 1 when any part fails; the scheduled sales sync rereads the seven days up to yesterday and keeps every day whose sales came by file.'
context_stage: 10.4-scheduled-sales-sync
bounded_context: pos
---

# ADR 10.4.0001 — How the syncs without a user run

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 10.4, issue #400). The isolation of failures, the exit code and the
recovery of lost days come from the issue. §4 to §6 are recommended options, reversible, listed in the PR for the
owner.

## Context

- [ADR 0.0.0037](./0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md) created the
  system actor and left the wiring to the first command. It says no HTTP object may carry the issuer.
- The use cases that sync exist: sales up to 7 days per call (ADR 10.3.0002), time records one page per call with a
  stored cursor (ADR 7.4.0001).
- [ADR 10.3.0002](./10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md) left to this Stage
  whether a scheduled sync may replace a day sent by file.
- The runtime image has the package and not `scripts/`.

## Decision

1. **One entrypoint in the package**: `python -m restaurant_hub.cli sync-sales` and `sync-timeclock`.
   It imports the composition root and no feature. Each module has its job in `adapters/inbound/cli/`, which names the
   parts and runs one of them. `wire_command_dependencies` is the only function that receives
   `IdentitySystemActorFacade`; a job receives only the issue of its own purpose.
2. **Which units**: the clocks come from the server configuration. The linked units come from
   `list_linked_units`, which crosses restaurants and **does not authorize**: there is no actor before knowing the
   restaurant. It is a registered exclusion
   ([ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md) §5), returns only addresses and has no route.
   Reading and writing each unit is authorized as always.
3. **A part that fails does not stop the others.** Exit code 0 when all worked, 1 when at least one failed, 2 when it
   did not run. Each part prints one line. Our own errors print their message, written without credential or personal
   data; any other error prints only its type, and the log keeps where it came from, without its message.
4. **The scheduled sales sync always rereads the seven days up to yesterday**, in the unit's time zone. That
   recovers the days in which it did not run and picks up a sale cancelled later. Today stays out: half a day would look like
   a closed one.
5. **It keeps every day whose sales came by file.** Nobody is there to confirm the replacement. The manual sync still
   replaces them, because a person chose the days. A day the file left at zero is replaced.
6. **A unit without keys or without a shop is not a failure**: the owner disconnected it. The line says so.
7. The scheduled sync leaves `imported_by` empty, as ADR 10.3.0002 §6 says and the API already documents. The actor's text
   `system:sales_sync` is not stored here.
8. **No lock between two commands.** Replacing a day takes the unit lock (ADR 10.1.0001) and importing time records takes
   the source lock and is unique by record number (ADR 7.4.0001), so running twice, or two at once, adds nothing.

## Alternatives considered

- **A script in `scripts/`**, as the erasure of customer data — rejected: it is not in the runtime image that the scheduler
  will call.
- **Only the days missing since the last sync** — rejected: a day read before the till closed would stay incomplete forever.
- **Go back as far as needed, in blocks of seven days** — postponed: nobody can tell a day lost by the command from a day
  before the PDV was used. Older days are synced by hand.
- **Overwrite the days sent by file** — rejected in §5; one line to change if the owner wants it.
- **Listing the restaurants through identity, then the links of each** — rejected: one query per restaurant, and the
  listing would also run before any actor.
- Do nothing — rejected: someone would have to press the button in every unit, every day.

## Consequences

- If the command stops for more than seven days, the older ones need the manual sync, 7 days at a time. Nothing warns about
  the gap except the days missing from the month.
- Each run changes `imported_at` of up to seven days per unit, usually with the same sales. The stock depletion (9.6)
  must compare the products, as the read facade says (L-SF4).
- A file sent between the reading of the stored days and the writing, milliseconds later, is replaced. The same window
  exists in the manual sync.
- A suspended restaurant keeps being synced, as [ADR 13.4.0001](./13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md)
  leaves commands outside HTTP unaffected.
- Units run one after the other. With many restaurants, the time of a run grows with them.

## References

- Issue #400; `docs/domain/pos/daily-sales.md` §7; `docs/domain/timeclock/attendance.md` §9;
  `docs/runbooks/operate-pilot.md` Step 7.
