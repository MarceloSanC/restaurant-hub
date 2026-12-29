---
title: ADR 13.6.0001 — Enabled modules are a versioned choice per restaurant, read against the list in the code, and only drive the menu
description: Architecture Decision Record
when-use: Reference before adding or renaming a product module, before changing which modules start enabled, before making a disabled module close its routes, or before charging per module
keywords: [adr, identity, module, settings, menu, optimistic-lock, tenant-wide, permission, default]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
adr_id: 13.6.0001
decision: 'Identity owns module_settings, one row per restaurant that has written it, with a JSONB map module → on/off under an integer version; a module missing from the row takes the default in the code, so a new module needs no data migration; GET /module-settings is for every restaurant role through a new tenant-wide view_module_settings, PUT replaces the whole choice over expected_version and requires manage_tenant; scheduling cannot be turned off; turning a module off only removes it from the menu, its routes keep answering.'
context_stage: 13.6-module-settings
bounded_context: identity
---

# ADR 13.6.0001 — Modules enabled per restaurant

> Short ADR (Nygard form) for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-28 (Stage 13.6, issue #358). The scope and §4 come from the issue. The defaults
of §3 were given with the task. "Scheduling cannot be turned off" (§3) is a product rule kept from
the current screen and listed in the PR for the owner.

## Context

- Which modules show in the menu is a preference stored in each browser (frontend ADR 0.0.0007 §3):
  another computer starts over. That ADR already says hiding a module is not access control.
- In that screen every module starts on and scheduling cannot be turned off. Stock, sales, table
  orders and delivery appear there only as "coming soon": they have no working screen.
- The scheduling settings already set the form for a restaurant-wide setting: read with a default at
  version 0, written whole under an optimistic version (ADR 4.8.0001).
- New modules will come, and the restaurants that already chose must not need a data migration.

## Decision

1. **Identity owns it**, next to the restaurant: every module's menu depends on it, and no other
   bounded context does.
2. **Two routes on the restaurant of the token.** `GET /module-settings` answers
   `{modules: {<module>: bool}, version}` with every module of the closed list: `scheduling`,
   `timeclock`, `inventory`, `pos`, `ordering`, `delivery`, `hub` (the bounded context names of ADR
   0.0.0034, and `hub`). `PUT /module-settings` takes the same map and `expected_version`, and
   replaces the whole choice. An unknown module and a missing module are refused (422): filling the
   missing one would erase a stored choice in silence. A stale version is refused (409) with both
   versions in the body.
3. **The list and the defaults live in the code** (`ProductModule`). `scheduling`, `timeclock` and
   `hub` start on; the other four start off until they have a screen. The row stores the map as it
   was written, and reading completes it: a module the row does not know takes the default, a stored
   module the code no longer knows is ignored. There is no backfill and no `CHECK` on the names.
   `scheduling` is always on, and turning it off is refused (422).
4. **Turning a module off only removes it from the menu.** No route reads this setting: the routes of
   a disabled module keep answering to whoever holds the permission. Closing them is another
   decision, to be taken with charging per module.
5. **Every restaurant role reads, only the owner writes.** Reading requires `view_module_settings`,
   new, tenant-wide, held by owner, manager, hr and employee and not by `platform_admin`. Writing
   requires `manage_tenant`, which only the owner holds. The admin acting as owner does both (ADR
   0.0.0029). Both use cases authorize their own target (ADR 0.0.0020). Being tenant-wide, the read
   also reaches an account that is a member of no unit, and a terminated employee whose account is
   still active: it is data of the restaurant, not personal, and deactivating the account ends it
   (ADR 0.0.0036).

```
[decision:C] module-storage — how is the choice stored so that a new module needs no data migration?
Escolha: one versioned row per restaurant with a JSONB map, completed by the code defaults on read · Alternativas: one boolean column per module; one row per module plus a version elsewhere; a default row written for every restaurant · Degrau (C): 1
Base: ADR 4.8.0001 §Decision 1–2 (defaults at version 0, one versioned row, atomic check) · issue #358 "Acrescentar um módulo novo não exige migration de dados por restaurante"
Verificado: sustenta (evidence-verifier e decision-reviewer, 2026-12-28)
Configuração candidata: nenhuma · Reversível: sim (the map converts to columns by migration)
```

```
[decision:C] module-permissions — which permissions guard reading and writing?
Escolha: new tenant-wide view_module_settings to read, existing manage_tenant to write · Alternativas: reuse view_schedule_settings to read; authorize by the token only, as GET /me; a new manage_module_settings to write · Degrau (C): 1
Base: ADR 4.8.0001, record 319-perm (same question for the scheduling settings) · ADR 3.4.0008 §Decision 3 (the exemption from naming a unit is granted to a permission, never to a role; it says nothing about the unit bypass of owner) · role.py (manage_tenant only in owner)
Verificado: parcial→corrigido (evidence-verifier, 2026-12-28: the base now states what ADR 3.4.0008 covers); decision-reviewer sem bloqueante
Configuração candidata: nenhuma · Reversível: sim (the role map is code)
```

## Alternatives considered

- **One boolean column per module** — rejected: each new module is a schema migration with a default
  for every restaurant.
- **`PATCH` with only what changed** — rejected: the settings already have one form, the whole value
  under a version.
- **Allow turning scheduling off** — rejected for now: the current screen does not, and the product
  is built around it. One line in the domain if the owner wants it.
- **Do nothing** — rejected: the choice stays lost between browsers.

## Consequences

- Changing a default in the code reaches the restaurants that never wrote and not the ones that did:
  their row already holds an answer for every module that existed then. When the stock screen ships,
  those owners turn it on themselves.
- The Stage that delivers the first screen of stock, sales, table orders or delivery also turns that
  module on by default, in `_ENABLED_BY_DEFAULT` (backend).
  **Note of 2026-12-28 (issue #389):** done for `inventory`, whose screens shipped with frontend
  Stages 9.1 to 9.3. It now starts on, and three modules start off instead of the four of §3.
  **Note of 2026-12-28 (issue #402):** done for `pos`, whose sales screen shipped with frontend
  Stage 10.1. It now starts on too, so two modules start off.
  **Note of 2026-12-29 (issue #409):** done for `delivery`, whose screens shipped with frontend
  Stage 12.1. Its routes without a login do not read the module, and open nothing until someone with
  `manage_deliveries` generates a link (ADR 12.4.0001 §8). Only `ordering` starts off.
- When the frontend Stage 13.3 (`13.3-module-settings-live`) reads this API, those four modules leave
  the menu's "Em breve" for the restaurants that never wrote. The module page says the owner hid the
  module, which is not true of a default: that Stage reviews the wording.
- Module names are persisted and public: renaming one is a data migration.
- The frontend uses two other names today, `pos` being equal: `table-orders` is `ordering` here, and
  `billing` is not a module. The Stage that moves the screen to this API maps them, and drops the
  browser preference.
- A client must send back every module it received, including one it does not know. One that read
  before a deploy that adds a module gets 422 (missing module), not 409, and must read again.
- There is no record of who changed the modules.

## References

- Issue #358; `roadmap.md` Stage 13.6; frontend ADR 0.0.0007
  (`frontend/docs/adr/0_0_0007-local-bridges-for-api-gaps.md`).
- [ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md),
  [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md),
  [ADR 0.0.0020](./0_0_0020-identity-use-cases-authorize-their-own-target.md),
  [ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md),
  [ADR 0.0.0034](./0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md).

## Nota — a rota sem login de ordering lê o módulo, e `ordering` continua desligado por padrão

**2026-12-28 — Stage 11.4, issue #385 ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md) §4).**
§Decision 4 ganha uma exceção: as três rotas sem login de ordering respondem 404 com o módulo
`ordering` desligado. As da equipe seguem como estavam. Por isso, a consequência "a Stage que entregar
a primeira tela liga o módulo por padrão" **não vale para `ordering`**: ligá-lo abre rotas públicas, e
quem o liga é o dono. Nota *append-only*; o corpo acima não foi editado.
