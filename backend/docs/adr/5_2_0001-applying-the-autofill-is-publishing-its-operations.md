---
title: ADR 5.2.0001 — The auto-fill preview returns ready-to-publish operations, and applying it is the existing publication
description: Architecture Decision Record
when-use: Reference before adding an "apply auto-fill" route or use case, before changing the preview's response or its uncovered-vacancy codes, before generating assignment ids elsewhere, or before changing what the auto-fill reads from staff and past schedules
keywords: [adr, scheduling, autofill, preview, publish, http, assignment-id, uncovered-vacancy, history]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 5.2.0001
decision: 'POST /units/{u}/schedules/{id}/autofill-preview (manage_schedule, expected_version) computes the ADR 5.1.0001 proposal over the saved schedule and writes nothing; it returns assign_employee operations with server-suggested ids, the uncovered demands with the domain codes and the resulting load per person; there is no apply use case — the client sends the operations to the existing publication, unchanged or edited.'
context_stage: 5.2-autofill-delivery
bounded_context: scheduling
---

# ADR 5.2.0001 — Applying the auto-fill is publishing its operations

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 5.2, issue #337). Closed by convention: it applies ADRs 4.1.0001,
4.3.0001 and 5.1.0001 to the delivery of the algorithm.

## Context

The roadmap block of Stage 5.2 asks for a preview and for an application that "writes allocations as
an editing draft". There is no draft: every saved change is the live schedule (ADR 4.1.0001). Writing
already has one path, `publish_schedule`, with the version check, the evaluation, the trail and the
e-mail (ADRs 4.3.0001, 4.4.0005, 4.6.0001). The frontend already planned a contract for the preview.

## Decision

1. **Preview.** `POST /units/{u}/schedules/{id}/autofill-preview`, body `{expected_version}`, 200,
   with the permission that edits the schedule, `manage_schedule`. It works on the **saved** schedule
   in the version the editor saw; another version is the usual 409. It writes nothing and sends no
   e-mail. `POST` because it computes over a version in the body, like `/evaluations`.
2. **Apply is publish.** No `apply_autofill`. The response carries `assign_employee` operations that
   go back as they came to `/publications` with the same `expected_version`. The manager may drop or
   change some of them first. The proposal introduces no violation (ADR 5.1.0001 §2), so unchanged it
   needs no acknowledgement; if staff or a neighbour week changed meanwhile, the publication
   re-evaluates and refuses or asks, as for any batch.
3. **Assignment ids are suggested by the server** and submitted by the client. ADR 4.3.0004 wants the
   same id in `evaluate` and `publish`, so that an acceptance matches; that holds, since the id is
   generated once, in the preview, and the client repeats it. Uniqueness is still checked on publish.
4. **Uncovered demands use the domain codes**: `reason` (`no_active_holder`, `holders_impeded`) and,
   per active holder, `already_in_band` or the violated `policies`, the same codes of a violation. No
   text: the screen translates. The planned contract had three merged reasons (`no_eligible_staff`,
   `workload_exhausted`, `unavailable`); a demand may have holders stopped by different things, and
   merging them on the server would lose who is stopped by what.
5. **Load per person** (`fairness`): every active record of the unit, with the minutes and weekend
   shifts of this schedule **after** the proposal, and the contracted minutes rounded to a whole
   number for display. Fixed: only shifts that count toward the load; on-demand: all of them.
6. **Inputs.** `StaffMember` gains `shift_preference` (law L-ST8), through the staff facade as period
   names. The history is one call to `list_ending_before(first_day, 8)`, which loads the schedules
   with a fixed number of statements.

## Alternatives considered

- `POST …/autofill` that computes and saves — rejected: a second write path, and the manager would
  publish what they have not seen.
- Apply use case that receives the proposal — rejected: it is `publish_schedule` with another name.
- Pairs without ids, the client generating them — rejected: every client would redo the same
  conversion, and nothing is gained.
- Preview over the unsaved batch of the editor — left out: the screen already asks to publish or
  discard first. An optional `operations` field can be added later without breaking the contract.
- Do nothing — rejected: the algorithm would have no consumer.

## Consequences

- The two answers may differ if something changes in between; the publication decides.
- A batch takes at most 500 operations (ADR 4.5.0003). A larger proposal has to be published in
  parts, with the version returned by each; any part of a proposal is also free of violations.
- The preview is computed on demand and costs CPU (ADR 5.1.0001 › Consequences); it is not cached.

## References

- Issue #337; `overview.md` §3; ADRs 4.1.0001, 4.3.0001, 4.3.0004, 4.4.0005, 4.5.0003, 5.1.0001.
