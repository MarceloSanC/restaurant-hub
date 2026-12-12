---
title: ADR 0.0.0008 — An autonomous orchestrator runs stages and issues in up to three worktrees, and the clean-context auditor merges
description: Architecture Decision Record
when-use: Reference before running docs/_arquivo/processo/PROMPT-orchestrator-autonomous.md, when auditing a PR merged by an orchestrated auditor, or before changing the parallel-worktree cap or who merges orchestrated PRs
keywords: [adr, process, orchestrator, autonomous, worktree, parallel, auditor, auto-merge, github-actions, git]
status: superseded
created_at: 2026-11-01
updated_at: 2026-12-12
adr_id: "0.0.0008"
superseded_by: "0.0.0027"
decision: An orchestrator session dispatches one fresh implementer session per stage or issue (PROMPT-stage-single-session / PROMPT-issue-single-session), each in its own worktree, at most three worktrees at once; the full CI gate runs on GitHub Actions; when the implementation ends, a fresh clean-context auditor audits the PR and, if it validates, rebases, merges and cleans up the branch and worktree.
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0008 — An autonomous orchestrator runs stages and issues in up to three worktrees, and the clean-context auditor merges

> ⚠️ **Errata (2026-11-02):** §Decision item 4 — the cleanup commands quoted there (`gh pr merge --merge --delete-branch`, then `worktree-rm.py <branch>` and a manual local-branch delete) do not hold with worktrees: `--delete-branch` leaves the remote branch behind when the local branch is checked out in a worktree, and `git branch -d` fails before `develop` is pulled. The decision (the auditor merges with a merge commit and cleans up) is unchanged; the operational sequence is `gh pr merge --merge` without `--delete-branch`, `git pull`, `docker compose down -v`, `worktree-rm.py <branch> --delete-remote` and a verification step — ver `docs/GIT-WORKFLOW.md` §"Merge e limpeza da worktree" (issue #81)

> ADRs are written and consumed in **English**, even when the rest of the project docs are in Portuguese.

## Status

`superseded`

> **Superseded (2026-12-12) by [ADR 0.0.0027](./0_0_0027-adopt-the-economic-harness-arm.md)** (issue #279): the Stage pipeline, the audit session and the merge by audit were replaced by `docs/COMO-TRABALHAMOS.md`. The text below is the record of how it worked until then.

Originally `accepted` — decided by Marcelo on 2026-11-01.

## Context

[ADR 0.0.0007](./0_0_0007-step-orchestrator-self-merges.md) lets the Step master session merge each stage after a clean-context re-audit, but it runs one stage at a time inside one Step and the master itself merges. The sponsor wants the open backlog (stages **and** standalone issues) to advance unattended and in parallel, with the master acting only as a dispatcher and decision point.

Three constraints shaped the rules:

- **Cost.** Each in-flight worktree is a live implementer session (or an auditor session) burning tokens; parallelism needs a hard cap.
- **Local machine.** `make check` spawns hundreds of processes (Avast freezes the PC, see memory notes), and parallel worktrees sharing one local Postgres produce false `ERROR at setup`/deadlocks. GitHub Actions already runs the exact `make check` with its own Postgres service on every `pull_request` (`.github/workflows/ci.yml`, ADR 2.3.0001), so the authoritative full gate can live there.
- **Merge latency.** Waiting for the master to collect each audit and then merge serializes the pipeline; the auditor already holds the clean-context judgment and the PR state.

## Decision

1. **Orchestrator.** A master session ([`PROMPT-orchestrator-autonomous.md`](../_arquivo/processo/PROMPT-orchestrator-autonomous.md)) writes no implementation. It picks the next open stages/issues from `docs/roadmap.md`, creates each worktree with `scripts/worktree-new.py` (never on the main checkout, which stays on `develop`), and dispatches a fresh implementer subagent with the filled-in `PROMPT-stage-single-session.md` or `PROMPT-issue-single-session.md`. It answers the implementers' forks itself through the `evidence-resolution` triage; only **P** forks reach the human.
2. **Cap: three worktrees.** At most **three** implementation worktrees exist at once, counting those whose PR is open but not merged. A new one opens only when one is removed, and only if it does not conflict with those in flight (criteria in `GIT-WORKFLOW.md` §"Branches em execução"). The orchestrator's own process-doc branch is not an implementation worktree.
3. **CI on GitHub Actions.** The implementer opens the PR as a **draft** at its first push so every push runs the full `make check` on Actions; locally it runs only focused checks (ruff/mypy on touched files, the affected tests against the worktree's own Postgres). Exit-gate evidence for `make check`/coverage is the Actions run (`gh pr checks`, `gh run view --log`), not a local rerun. The implementer marks the PR ready when its exit gates hold.
4. **The auditor merges.** When the implementer reports, the orchestrator dispatches a **fresh** auditor subagent (`stage-audit` / `issue-audit`). The auditor judges, applies in-scope fixes on the branch, writes the audit verdict comment and the `complete` label, and — only if the merge conditions hold (label `complete`; no open blocker; Actions green on the PR head, including `audit-gate`; branch rebased on `origin/develop` with no foreign-scope commits; no pending P fork) — merges with a merge commit (`gh pr merge --merge --delete-branch`), runs `docker compose down -v` in the worktree, `python scripts/worktree-rm.py <branch>`, and deletes the local branch. Any failing condition → no merge; the auditor reports and the orchestrator parks the item.
5. The approval exception is registered in the owning doc, `GIT-WORKFLOW.md` §Gates de PR (CONVENTIONS §0); the prompts carry pointers.

## Alternatives considered

### Alternative A — The orchestrator merges (as in ADR 0.0.0007)
- **Pros:** keeps the judge (auditor) separate from the actor (merger); the label writer cannot merge.
- **Cons:** the master must hold every PR state in its context and serializes merges behind its own turns.
- **Why rejected:** the sponsor chose to give the merge to the clean-context auditor. The anti-bias property that matters — the implementer never judges its own work — is preserved.

### Alternative B — Keep the full `make check` local before every commit
- **Pros:** red never reaches the remote.
- **Cons:** with three worktrees, local process churn freezes the machine and the shared Postgres yields false failures.
- **Why rejected:** Actions runs the same `make check` with an isolated Postgres; drafts keep red runs off reviewers.

### Alternative C — No cap, or the old cap of two branches without PR
- **Pros:** more throughput / continuity with the manual rule.
- **Cons:** unbounded token spend; the old rule ignores PR-open branches that still hold a worktree and an auditor session.
- **Why rejected:** the sponsor fixed three worktrees as the cost ceiling.

## Consequences

### Positive
- The backlog advances unattended, three items at a time, with the human only on P forks.
- The local machine runs only focused checks; the gate of record is reproducible on Actions.

### Negative
- The auditor both writes `complete` and merges: a lapse in that single session reaches `develop` without a second look. Mitigated by the merge conditions being objective (Actions green, `audit-gate`) and checked by command output, not judgment.
- A red Actions run is found after the push rather than before the commit; fixes land as extra commits on the draft.
- As in ADR 0.0.0004/0.0.0007, there is no branch protection on this plan: the merge conditions are honor-system.

## References

- `docs/_arquivo/processo/PROMPT-orchestrator-autonomous.md`
- `docs/_arquivo/processo/PROMPT-stage-single-session.md` §REGRA DE PR, `docs/_arquivo/processo/PROMPT-issue-single-session.md` §REGRA DE PR
- `docs/GIT-WORKFLOW.md` §Princípios fundamentais #7, §Gates de PR, §Branches em execução
- `docs/_arquivo/processo/PIPELINE.md` §11.1
- `.github/workflows/ci.yml`, `.github/workflows/audit-gate.yml`
- [ADR 0.0.0004](./0_0_0004-autonomous-overnight-mode.md), [ADR 0.0.0007](./0_0_0007-step-orchestrator-self-merges.md)

## Nota — o teto passa de três para seis worktrees (issue #190)

**2026-11-16 — o número de §Decision 2 muda de três para seis; o resto da decisão continua
valendo.** Decisão do sponsor (Marcelo) em 2026-11-16, registrada na issue #190: a orquestração
autônoma passa a ter no máximo **seis** worktrees de implementação ao mesmo tempo. Onde este
ADR dá *three* como o teto, leia-se seis: o título, o campo `decision` do frontmatter,
§Decision 2 (*"Cap: three worktrees"*), o contra da Alternativa B (*"with three worktrees"*),
o motivo da rejeição da Alternativa C (*"the sponsor fixed three worktrees as the cost
ceiling"*) e a consequência positiva *"three items at a time"*.

**Por quê.** O três era um teto de custo. O corpo deste ADR registra como custo a sessão viva
de cada worktree (§Context, *Cost*) e não fala da cota do GitHub Actions; esse segundo motivo
vem da issue #190. Ela diz que o teto foi fixado quando o CI consumia a cota do Actions
(§Decision 3 manda o `make check` completo para o Actions a cada push de cada PR, e o
repositório era privado, como registra o ADR 1.1.0002), que o repositório passou a público em
2026-11-02 e que, com isso, o Actions deixou de ser o limite de custo. Conferido em 2026-11-16:
`gh repo view --json visibility` devolve `PUBLIC`. A data da virada é a que a issue informa;
não foi medida aqui. Nesse contexto o sponsor subiu o teto para seis.

**O que não muda.** Continua havendo teto, porque cada worktree em voo ainda segura uma sessão
viva (§Context, *Cost*) e a máquina local continua rodando só checks focados (§Context, *Local
machine*; §Decision 3). O PR aberto e ainda não mergeado continua contando na vaga. Uma
worktree nova só abre quando outra é removida, e só se não conflita com nenhuma das em voo,
pelos critérios de `GIT-WORKFLOW.md` §"Branches em execução" (dependência, arquivos disjuntos,
ponto compartilhado e disputa pelo mesmo Postgres). A branch de docs de processo do próprio
orquestrador continua fora da conta. Os itens 1, 3, 4 e 5 de §Decision não foram tocados.

Nota *append-only*; o corpo acima não foi editado.
