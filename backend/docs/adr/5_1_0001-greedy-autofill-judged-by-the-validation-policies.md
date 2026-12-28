---
title: ADR 5.1.0001 — Auto-fill is a greedy strategy judged by the validation policies, with a lexicographic choice and a weekly rate of bad shifts
description: Architecture Decision Record
when-use: Reference before changing how the auto-fill orders vacancies or chooses a record, before changing the fairness points or window, before persisting the named-period map per restaurant, before replacing the heuristic with a solver, or when Stage 5.2 builds the request and shows the uncovered vacancies
keywords: [adr, scheduling, autofill, greedy, fairness, heuristic, tie-break, day-period, overflow, uncovered-vacancy]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 5.1.0001
decision: 'The v1 auto-fill is a deterministic greedy AutofillStrategy that only adds allocations; every candidate is judged by the Stage 4.2 evaluator and refused by any violation that includes it, block or warn; vacancies go tightest first, then bad shifts, then chronological; the record is chosen by fixed schedule, preference not contradicted, lowest rate of bad-shift points per worked week (bad shifts only), preference matched, lowest load, record id; the named-period map gets a single default in scheduling.'
context_stage: 5.1-autofill-domain
bounded_context: scheduling
---

# ADR 5.1.0001 — Greedy auto-fill judged by the validation policies

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 5.1, issue #326). The requirements come from `overview.md` §3 and
ADRs 3.1.0004, 3.1.0006, 4.1.0003 and 4.1.0012. The choices marked **[product]** have no source
that decides them: the recommended, reversible option was taken by the implementing session and
is open to the sponsor.

## Context

`overview.md` §3 asks for an auto-fill that respects contracted load, shift preference and
unavailability, uses fixed-schedule people first and on-demand people as overflow, and distributes
weekends and bad shifts fairly from history, without cost optimization. The roadmap leaves the
heuristic, the fairness weights and the tie-break to this ADR. The pilot has dozens of employees
(ASSUM-5). The Stage 4.2 evaluator already answers "is this allocation valid".

## Decision

1. **Strategy and output.** `AutofillStrategy.propose(AutofillRequest) -> AutofillProposal`, pure
   and deterministic. The proposal holds `(demand, employee)` pairs, without allocation ids (the
   client creates them, ADR 4.3.0004), and the demands still open. It only adds: what the manager
   allocated stays, counts toward load, rest and fairness, and is never corrected. It fills up to
   the target, counting only active records (ADR 4.1.0006), and matches by held function only.
2. **The evaluator is the judge.** `AllocationJudge` adds the candidate to a cut of the schedule
   holding only that record's bands (and neighbours) and runs `evaluate`. Any violation that
   **includes the new allocation** refuses it, `block` or `warn`: accepting a warning is a human act
   (ADR 4.1.0001 §1) **[product]**. Disabled policies stay disabled, with two exceptions: overlap
   (physical impossibility) and contracted load in the excess direction, because the load is what
   defines "overflow". The configured tolerance applies.

   ```
   [decision:E] D-FORCED — do overlap and contracted load bind the auto-fill when the restaurant disabled the policy?
   Escolha: yes, both · Alternativas: follow the restaurant switch
   Base: overview.md §3 "respeita carga, preferência de turno e indisponibilidade; (…) usa sob demanda como transbordo quando os fixos estouram"; ADR 4.1.0003 (a), overlap row "physical impossibility"
   Verificado: não verificado (§4.2) — quotes read from the source by the author; no port, schema, API or access rule
   Configuração candidata: nenhuma · Reversível: sim
   ```
3. **Order of the vacancies.** Smallest slack (records admitted at the start minus open places),
   then more bad-shift points, then start, end and demand id. Tight vacancies first protects
   coverage; bad shifts before common ones keeps the load of fixed people from running out before
   the weekend.
4. **Choice of the record** — lexicographic, the smallest wins, no tuned weights:
   1. fixed schedule before on-demand;
   2. declared preference not contradicted (the band's dominant period, the one with most minutes);
   3. only in a bad shift, the lowest **rate**: points divided by weeks worked in the window plus
      the current one;
   4. matched preference before undeclared — after the rate, so that declaring a preference does
      not earn every weekend;
   5. lowest load: fraction of the contract for fixed, minutes of the week for on-demand;
   6. record id.

   A shift is worth 1 point if its operational day is Saturday or Sunday, plus 1 if it enters the
   overnight period. The window is the 8 weeks before the schedule **[product]**. The rate, not the
   raw count, keeps newcomers and people back from leave from paying for weekends they were not
   there for. Rates and loads are exact `Fraction`.
5. **Named-period map.** `DayPartMap` belongs to scheduling (ADR 3.1.0004). Default: overnight
   00:00, morning 06:00, afternoon 12:00, night 18:00 **[product]**, in one place
   (`DayPartMap.default()`). Scheduling keeps its own enum, `DayPart`, with the same four values: the
   preference crosses the boundary as a value, and scheduling never names the staff type
   (`test_bc_independence.py`). Per-restaurant persistence is left to the Stage that lets it be edited.
6. **Uncovered demands** carry the missing count, a reason (`no_active_holder` or
   `holders_impeded`) and, per active holder of the function, the violated policies or
   `already_in_band`. They are computed against the final proposal, which is what the screen shows.

## Alternatives considered

- Exact solver (CP-SAT/ILP) — rejected for v1: new dependency and harder to explain; the protocol
  lets it in later.
- Weighted sum of criteria — rejected: weights without data to tune them, and a large load gap could
  silently beat "fixed first".
- Refuse only `block` — rejected: under the defaults, rest, daily and weekly caps are `warn`, so the
  proposal would break them by itself and ask for a dozen acknowledgements.
- Reimplement the checks as fast counters — rejected: two places for "is this allocation valid"
  (ADR 4.2.0002, Alternative A); the cut costs little.
- Chronological order — rejected: load runs out before the weekend.
- Do nothing — rejected: Step 5 is this algorithm.

## Consequences

- A proposal never introduces a violation, so applying it needs no acknowledgement. The cost is that
  a vacancy may stay open that the manager could cover by accepting a warning; the impediments say so.
- Greedy is not optimal: with no backtracking, it may leave open a vacancy another combination would
  cover, and a short team is spent on the tightest demands instead of being spread over the week.
- A fixed person who dislikes the shift is chosen before an on-demand person who prefers it.
- Measured on the development machine: about 1.4 s for 60 people and 252 vacancies, with full
  neighbour weeks. Only the target schedule and the neighbours of each record are re-evaluated.
- Stage 5.2 must read the shift preference, which `StaffMember` does not carry yet, and up to 8 past
  schedules; `context.previous` alone does not count toward fairness. Domain docs still disagree with
  the roadmap on "draft": how the proposal is applied belongs to 5.2.

## References

- Issue #326; `overview.md` §3, ASSUM-5; `docs/domain/scheduling/shift-scheduling.md` §3.2, §3.10.5.
- ADRs 3.1.0004, 3.1.0006, 4.1.0001, 4.1.0003, 4.1.0006, 4.1.0012, 4.2.0002, 4.3.0004.
