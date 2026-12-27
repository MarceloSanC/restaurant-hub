---
title: ADR 0.0.0030 — `APP_ENV` defaults to production, and outside development/test the boot refuses the `ConsoleSender`
description: Architecture Decision Record
when-use: Reference before adding an environment-dependent behaviour, before deploying the API image, before wiring the real e-mail adapter (Stage 6.2), or before adding a boot-time configuration check
keywords: [adr, app-env, environment, boot, fail-fast, fail-closed, email, console-sender, deploy, issue-171]
status: accepted
created_at: 2026-12-14
updated_at: 2026-12-14
adr_id: "0.0.0030"
decision: 'A new setting `app_env` (`APP_ENV`), typed `Literal["development", "test", "production"]`, defaults to `production`. When no `EmailSender` is injected, the composition root builds the sender through `ConsoleSender.for_environment(cfg.app_env)`, which raises `RuntimeError` with a message naming `APP_ENV` and the fix unless the environment is `development` or `test`. Local runs declare `APP_ENV=development` (`.env.example`, docker-compose), the test suite declares `test` (`tests/conftest.py`, `setdefault`), and the deploy image sets nothing, so it refuses to boot until Stage 6.2 wires a real sender.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0030 — `APP_ENV` defaults to production; outside development/test the boot refuses the `ConsoleSender`

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form, at most two pages): one written for an N2 change of
> `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — decided in issue #171 (standalone issue, hence the `0.0` prefix). The forks were
closed by convention (records below); the sponsor delegated the P forks to the session, which
took the recommended option. The number was checked free on `develop`, on every remote branch
and in every open worktree on 2026-12-14 (`0.0.0029` is taken by the branch of issue #282).

## Context

`wire_dependencies` falls back to `ConsoleSender` when no `email_sender` is injected, and that
adapter writes the whole message body to stdout. Since issue #114 the body carries the owner's
invitation link, and since Stage 2.5 every invitation and password-reset link: whoever reads the
server log of a pilot can set a password before its owner does. The real adapter (Resend) is
Stage 6.2's, with the sponsor's credential; until then nothing stops a deploy from running with
the console sender.

There is no "development" signal to gate on. `debug` cannot be it: `debug=false` is the
`Settings` default and the test suite boots with it (`settings.py`, the comment on the signing
secret). The process can start in four ways, and each must still work: the test suite, `make
run` on the host, the docker-compose dev service, and the runtime image (CI imports
`restaurant_hub.main` in it, and that import builds the app).

## Decision

1. **Signal.** `Settings.app_env: Literal["development", "test", "production"] = "production"`,
   from `APP_ENV`. An unknown value (`dev`, `prod`) fails validation instead of becoming a fourth,
   silent environment.
2. **Guard.** `ConsoleSender.for_environment(app_env)` returns the adapter only for
   `development` and `test` (an allow-list) and otherwise raises `RuntimeError`, whose message
   names `APP_ENV`, the leak and the fix. The composition root calls it in its one existing line
   (`email_sender if email_sender is not None else ConsoleSender.for_environment(cfg.app_env)`).
   The refusal lives in the adapter because the layout charter keeps `raise` and helper functions
   out of the composition root ("a recusa mora no use case ou no adapter que a decide").
3. **Who declares what.** `.env.example` and the compose `app` service set `development`;
   `tests/conftest.py` does `os.environ.setdefault("APP_ENV", "test")`; the Dockerfile sets
   nothing. The `docker-build` workflow imports the runtime image with `-e APP_ENV=test` (it checks
   packages, not the environment) and asserts that, without `APP_ENV`, the import fails with the
   refusal message.
4. An injected `EmailSender` boots in any environment: the guard is about the console adapter,
   not about production. Stage 6.2 replaces the fallback with the real adapter.

```
[decision:C] D1 — default de APP_ENV quando a variável falta
Escolha: production (falha fechado) · Alternativas: development (falha aberto), sem default (obrigatória) · Degrau (C): 2
Base: .claude/skills/evidence-resolution/SKILL.md §3 degrau 2 "fork que toca autenticação, isolamento de tenant ou dado pessoal → a opção **fail-closed**" · backend/src/restaurant_hub/shared/infrastructure/config/settings.py (bloco Segurança / tokens) "a suíte de testes sobe com `debug=false` (é o default de `Settings`)"
Verificado: parcial→corrigido — evidence-verifier, 2026-12-14: a citação ao ADR 2.2.0002 como regra geral voltou parcial (o "here" dele é o guard de autorização) e saiu da base; degrau 2 e o comentário do settings sustentam
Configuração candidata: nenhuma · Reversível: sim (trocar o default é uma linha; os ambientes declarados não mudam)
```

```
[decision:C] D2 — onde mora a recusa
Escolha: classmethod `ConsoleSender.for_environment` no adapter · Alternativas: função ou `raise` no composition root, validator em `Settings` · Degrau (C): 1
Base: scripts/check_layout.py (charter do composition root) "`raise` no composition root. Quem monta o grafo não recusa pedido; a recusa mora no use case ou no adapter que a decide." · docker-build.yml passo "A app importa na runtime" + main.py `app = create_app()`
Verificado: sustenta — check_layout reprovou a primeira versão (função e raise no composition root) nesta sessão; evidence-verifier conferiu o passo do CI e o main.py
Configuração candidata: nenhuma · Reversível: sim
```

## Alternatives considered

- **Default `development`** — rejected: a deploy that forgets the variable leaks the links in
  silence, which is the failure this issue exists to remove.
- **No default (required variable)** — rejected: every place that builds `Settings` without the
  environment (unit tests with `_env_file=None`, scripts) would break for a value that only the
  boot path reads.
- **Gate on `debug`** — rejected: the test suite runs with `debug=false`.
- **Validator in `Settings` refusing `production`** — rejected: `Settings` does not know whether
  a sender was injected, and it would refuse production even once 6.2 wires the real adapter.
- **`make run` exporting `APP_ENV=development`** — rejected: the process environment overrides
  the `.env` file, so it would silently win over a declared value; the one-line `.env` change is
  explicit and the refusal message says what to set.

## Consequences

- The deploy image refuses to boot until Stage 6.2 wires the real `EmailSender`. That is the
  acceptance criterion of #171, not a regression: the pilot cannot run with the console sender.
- An existing local `.env` without `APP_ENV` (and the worktrees `scripts/worktree-new.py` copies
  it into) makes `make run` stop at boot with the message `... defina APP_ENV=development`. One
  line per checkout.
- `APP_ENV` becomes part of the deploy contract: Stage 6.2 sets `APP_ENV=production` explicitly
  and is the first place a second boot-time check (the default `JWT_SECRET_KEY`, also escalated to
  6.2) can key on the same signal instead of `debug`.

## References

- Issue #171; issue #114 (finding F1), PR #160; ADR 0.0.0018 §Negative.
- ADR 0.0.0004 §Decision 7 (nothing leaves the machine in an autonomous run).
- `src/restaurant_hub/shared/infrastructure/config/settings.py`,
  `src/restaurant_hub/shared/infrastructure/email/console_sender.py`,
  `src/restaurant_hub/composition_root.py`, `tests/conftest.py`,
  `tests/unit/shared/test_console_sender_boot_guard.py`, `.github/workflows/docker-build.yml`.
