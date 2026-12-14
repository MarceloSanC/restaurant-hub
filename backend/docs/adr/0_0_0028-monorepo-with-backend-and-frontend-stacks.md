---
title: ADR 0.0.0028 — One repository with a backend and a frontend stack
description: Architecture Decision Record
when-use: Reference before moving a file between backend/, frontend/ and the repository root, adding a CI job or a git hook, or changing where the worktree scripts, the .claude harness or the pre-commit config live
keywords: [adr, monorepo, ci, git-hooks, worktree, harness, frontend]
status: accepted
created_at: 2026-12-13
updated_at: 2026-12-13
adr_id: "0.0.0028"
decision: The repository becomes a monorepo with two independent stacks, backend/ (everything that was at the root) and frontend/ (imported with the full history of the frontend repository's develop), and a thin root that holds only what belongs to the whole repository — CI with one always-running job per stack, the .claude harness, the pre-commit config, .gitattributes, .gitignore and the entry README/CLAUDE.md.
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0028 — One repository with a backend and a frontend stack

> Short ADR (N2 of `docs/COMO-TRABALHAMOS.md` §1): layer/structure rule, CI, more than one stack.

## Status

`accepted` — by the owner's request in issue #288 ("the same arrangement as order-hub"). The
placement choices below are conventions without an external source; each follows order-hub where
it has an answer and the existing project rule where order-hub has none.

## Context

The SPA lived in a separate repository (`restaurant-hub-frontend`) that already shared the
backend's git conventions by reference (`../restaurant-hub/docs/GIT-WORKFLOW.md`). Two
repositories meant two CI setups, two worktree scripts and two places to look for one feature that
crosses the HTTP contract. order-hub solved the same problem with one repository, a `backend/` and
a `frontend/` folder, and a root that holds only what belongs to both.

Forces specific to this repository:

- Every backend tool (Makefile, `uv`, `pyproject.toml`, `docker compose`, the scripts) resolves
  paths from the folder it runs in; the backend's tests read root-level files (`ci.yml`,
  `.pre-commit-config.yaml`, `.claude/hooks/`) by path.
- Claude Code reads `.claude/` from the project root (`${CLAUDE_PROJECT_DIR}`), and the hooks in
  `.claude/settings.json` point there.
- The git hooks are installed once, in the main checkout, by `scripts/install_hooks.py` (issue
  #100), and the pre-commit framework always runs from the git root.
- The nightly mutation run copies the backend into `mutants/` and runs the suite from there.

## Decision

1. **Layout.** Everything that was at the root moves to `backend/` with `git mv` (history follows
   with `--follow`). The frontend's `develop` (09868c98, which contains its `main`) is rewritten
   with `git filter-repo --to-subdirectory-filter frontend` and merged with
   `--allow-unrelated-histories`, so `git log -- frontend/` shows its 113 commits. The PR is merged
   with a merge commit, never squashed.
2. **Root.** `.github/`, `.claude/` (hooks, agents and the skills of both stacks — no name
   collided), `.pre-commit-config.yaml`, `.gitattributes` (the only one; the frontend's nested one
   was dropped, the root rules cover it), `.gitignore` (repository-wide rules; each stack keeps its
   own), `ruff.toml` (makes `.claude/hooks/*.py` inherit `backend/pyproject.toml`), `README.md` and
   `CLAUDE.md` as entry points. Each stack keeps its `CLAUDE.md`, `README.md` and docs; paths inside
   a stack's docs are relative to that stack.
3. **CI.** `ci.yml` has a `backend` and a `frontend` job, each with
   `defaults.run.working-directory` set to its stack, both running on every event with no `paths`
   filter: a job skipped by a path filter never reports, and a required check that never reports
   blocks the PR forever (order-hub's rule). `docker-build.yml` and `mutation.yml` are backend-only
   and run inside `backend/`.
4. **Git hooks.** The pre-commit framework is kept (its parity tests from issues #7 and #99, and the
   one-installer rule of issue #100, stay valid) and its config moves to the root, because
   pre-commit always runs from the git root. Tool hooks point `uv` at the backend: `--project
   backend` when they receive the commit's files (paths stay root-relative), `--directory backend`
   when they run a Makefile target's command. `commit-msg` validates every commit of both stacks.
   The frontend has no pre-commit tool hook; its gate is `npm run check` and the `frontend` job.
5. **Worktrees.** The scripts stay in `backend/scripts/` (order-hub keeps them per stack), and one
   worktree serves both stacks: the `.env` and venv go to `<worktree>/backend/`, and `npm ci` runs
   in `<worktree>/frontend/`. Because compose names a project after the compose file's folder
   (`backend` in every worktree), `worktree-new.py` writes `COMPOSE_PROJECT_NAME=<worktree folder>`
   to the backend `.env`, keeping the per-worktree project names that `worktree_docker.py` and
   `worktree-rm.py` already rely on. The frontend's own `worktree-*.mjs` were removed.
6. **Tests that read the root** find it by walking up to the first folder with `.git`
   (`tests/_monorepo.py`, and the same walk in `scripts/check_harness.py`), not by `parents[N]`: in
   the mutation run the suite lives in `backend/mutants/`, whose parent is `backend/`. Root files
   therefore leave the mutmut `also_copy`, and the guard of `test_mutation_scope.py` measures only
   what is tracked under `backend/`.

## Alternatives considered

- Root-level `.githooks/` dispatchers with `core.hooksPath`, as order-hub does — rejected:
  `core.hooksPath` is shared by every worktree, so setting it from the new layout would silently
  disable the hooks of the main checkout and of every worktree still on the old layout until they
  merge; it would also replace the tested pre-commit setup with untested shell.
- `.claude/` inside each stack (order-hub's catalog per stack) — rejected: the hooks in
  `.claude/settings.json` resolve from `${CLAUDE_PROJECT_DIR}`, the repository root.
- Keep two repositories — rejected: the owner asked for one (issue #288).

## Consequences

- One PR can change both sides of the HTTP contract; the title tag (`[back]`, `[front]`, `[root]`,
  `[back+front]`) tells which stack a PR or issue is about.
- Every backend command runs from `backend/`. The main checkout must move its untracked `.env`
  into `backend/` after the merge, and set `COMPOSE_PROJECT_NAME=restaurant-hub` there to keep the
  Postgres volume it already has (without it the project becomes `backend`, with an empty volume).
- The frontend job runs on backend-only PRs (about a minute); the cost is accepted for the
  always-reporting rule.
- Branches created before this change keep the old layout until they rebase; `worktree-new.py`
  still reads their root `.env` when it picks free ports.

## References

- Issue #288; order-hub's `.github/workflows/ci.yml` header (the always-running rule).
- [ADR 0.0.0027](./0_0_0027-adopt-the-economic-harness-arm.md) (the process this change follows).
- Issues #7, #87, #99, #100 (pre-commit parity, mutmut copy, hook installation).
