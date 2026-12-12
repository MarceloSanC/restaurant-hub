---
title: ADR 0.0.0027 — Adopt the economic harness arm from food-intel
description: Architecture Decision Record
when-use: Reference before reintroducing a Stage pipeline artifact (concept/technical, checkpoints, audit session, audit label, docs-check in the gate), or when comparing the two arms of the harness A/B
keywords: [adr, process, harness, ab-test, pipeline, audit, docs-check, ci, mutation]
status: accepted
created_at: 2026-12-12
updated_at: 2026-12-12
adr_id: "0.0.0027"
decision: The Stage pipeline (PIPELINE, session prompts, Stage lifecycle runbook, audit session and audit label, process and meta skills, docs-check in make check and CI) is replaced by the short guide docs/COMO-TRABALHAMOS.md with N0/N1/N2 triage, brought from the economic arm that food-intel promoted to develop; the nightly mutation run stays.
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0027 — Adopt the economic harness arm from food-intel

> ADRs are written and consumed in **English**, even when the rest of the project docs are in Portuguese.

## Status

`accepted` (issue #279). Supersedes [ADR 0.0.0004](./0_0_0004-autonomous-overnight-mode.md),
[ADR 0.0.0007](./0_0_0007-step-orchestrator-self-merges.md),
[ADR 0.0.0008](./0_0_0008-autonomous-orchestrator-parallel-worktrees.md),
[ADR 0.0.0021](./0_0_0021-planned-full-gate-budget-per-stage.md) and
[ADR 0.0.0022](./0_0_0022-audit-session-closes-the-pr-it-validated.md).

## Context

The same harness family runs in two repositories. In food-intel the owner ran an A/B between the
full Stage pipeline and an **economic arm** aimed at token and CI cost (plan
`PLANO-ECONOMIA-TOKENS-E-CI`), and promoted the economic arm to `develop` in food-intel PR #1153.
Its harness commits, in order: `1611c9fda` (CI stops policing the pipeline), `86c338599` (roadmap
per-Step detail archived), `9d1ebadf8` (process and meta skills removed), `5041e085f` (pipeline
replaced by `docs/COMO-TRABALHAMOS.md`), `9be2540f5` (`CLAUDE.md`/`AGENTS.md` trimmed),
`4a110c871` (script tests aligned). The triage follows `PROTOCOLO-DESENVOLVIMENTO.md` of
project-orchestrator (N0/N1/N2 by triggers read on the diff, short ADR only for N2).

Here the pipeline cost was of the same shape: ~200 KB of process docs loaded by session prompts,
~2,000 lines of audit skills, a `docs-check` of 13 validators in every `make check`, a full-history
checkout only for one of them, and a PR label that a separate audit session had to flip before
merge. The owner asked to bring the economic arm over so both repositories run the same arm.

## Decision

- `docs/COMO-TRABALHAMOS.md` is the task guide: N0/N1/N2 triage, search before creating, read on
  demand, a test level per Task (`make check-fast TESTS=...`), `make check` once at the end,
  `/code-review` before the PR, merge only when the human asks.
- `PIPELINE.md`, the five `PROMPT-*.md` and `RUNBOOK-STAGE-LIFECYCLE.md` move to
  `docs/_arquivo/processo/`; the per-Step detail of the roadmap moves to `docs/_arquivo/`.
- Skills `stage-audit`, `issue-audit`, `skill-builder`, `didatic-explanation`,
  `task-ordering-hex` and `git-versioning-pointer` are removed. Domain and architecture skills,
  `evidence-resolution` and its three agents stay.
- `make check` and CI drop `docs-check` (the validators stay, runnable on demand) and the
  `fetch-depth: 0` it needed; workflows `stage-issue-audit.yml` and the `audit-status` job are
  removed.
- **Differs from food-intel:** the nightly mutation job stays, moved from `audit-gate.yml` to its
  own `mutation.yml` — it measures the test suite on the access modules and the scheduling
  adapter, not the pipeline (food-intel never had one). The `triage_gate` and `git_guard` hooks
  stay (food-intel has no hooks). The ADR template stays at `docs/templates/adr.md`, shortened,
  instead of a new root `templates/`. There is no `AGENTS.md` here, and the base stays `develop`
  (the food-intel `exp/wave1-economic` base change, `d2cf46fa5`, is not brought).

## Alternatives considered

- Keep the full pipeline — rejected: the owner chose to run the economic arm in both repositories.
- Keep `docs-check` in the gate with only the code-facing validators — rejected for now: same cut
  as food-intel keeps the arms comparable; the validators remain one `make docs-check` away.
- Drop the mutation job with `audit-gate.yml` — rejected: it guards test quality on code, which is
  what the economic arm keeps.

## Consequences

### Positive
- A session loads `CLAUDE.md` (~4 KB) and the guide (~8 KB) instead of a session prompt plus the
  pipeline; `make check` runs 13 fewer scripts.
- An N0 change produces no document besides issue and PR.

### Negative
- Docs drift (roadmap anchors, ADR code citations, LAYOUT tree, decision record format) is no
  longer caught at PR time; it shows up only when someone runs `make docs-check`.
- No clean-context audit before merge; the human merges, after `/code-review`.

### Neutral / trade-offs accepted
- `docs/stages/` stays as history; old ADRs and docs keep links into `docs/_arquivo/processo/`.
- `Read(./docs/_arquivo/**)` deny in `.claude/settings.json` is proposed to the owner, not applied
  (the settings file is the owner's).

## References

- food-intel PR #1153 and commits above; project-orchestrator `docs/PROTOCOLO-DESENVOLVIMENTO.md`.
- Issue #279.
