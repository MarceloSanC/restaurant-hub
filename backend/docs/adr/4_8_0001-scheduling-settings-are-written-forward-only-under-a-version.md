---
title: ADR 4.8.0001 — The restaurant writes its scheduling settings forward-only, under an optimistic version, through an owner-only tenant-wide route; a calendar change leaves the transition gap or overlap declared, not filled
description: Architecture Decision Record
when-use: Reference before changing how the tenant scheduling settings are read or written, before adding a transition period between calendars, before granting manage_schedule_settings to another role, or before adding a tenant-wide scheduling route
keywords: [adr, scheduling, settings, calendar, validation, optimistic-lock, tenant-wide, access-guard, transition]
status: accepted
created_at: 2026-12-13
updated_at: 2026-12-27
adr_id: 4.8.0001
decision: 'GET and PUT /scheduling-settings read and write the whole tenant settings (calendar and validation) under an integer version (0 = never written, defaults served) checked optimistically; both require the tenant-wide manage_schedule_settings through a new AccessGuard.authorize_tenant; the port gains find_versioned_settings and save_settings (laws L-CF2, L-CF3) over a version column added by migration 0009; a calendar change is forward-only and the 1-6 day gap (week start) or the cutoff hour gap/overlap between the last old and the first new schedule is declared, not filled; no audit trail of the settings in v1.'
context_stage: 4.8-scheduling-settings
bounded_context: scheduling
---

# ADR 4.8.0001 — Writing the scheduling settings

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of `docs/COMO-TRABALHAMOS.md` §1.

## Status

`accepted` — 2026-12-13 (Stage 4.8, issue #285). Decisions 4 and 6 are product forks (class P)
that the sponsor delegated to the implementing session; the recommended option was taken and is
marked "delegated" below. The rest follows from the cited ADRs and code (class E/C).

## Context

Until now scheduling only **reads** the tenant settings (`ScheduleConfigRepository.find_settings`)
and every tenant runs on the domain defaults (`_inputs.py` › `settings_of`). Stage 4.8 adds the
write. The forces:

- The calendar is **snapshotted** on the schedule at creation (ADR 4.1.0009); the validation config
  is read on every evaluation. So a new calendar can only apply to schedules created afterwards
  (concept 4.3 §7 D-CONFIG), while a new validation applies at once.
- Publication already refuses or asks only what the batch **introduces** (ADR 4.3.0001): it compares
  before and after with the same config. A violation that exists only because the validation changed
  is pre-existing for the next publication.
- Periods are 7 days from the week start (ADR 4.1.0002 §1) and the days of a unit never overlap
  (L-SC2). Changing the week start leaves 1 to 6 days between the last old-calendar schedule and the
  first new-aligned day; changing the cutoff leaves an hour gap (later cutoff) or an hour overlap
  (earlier cutoff) between them.
- `manage_schedule_settings` is tenant-wide and owner-only (ADR 4.5.0001 §Decision 5), but the
  scheduling `AccessGuard` requires a unit (ADR 4.5.0003), and staff's port shows why an optional
  unit is a trap: `unit_id is None` does not tell a tenant-wide permission from a role bypass.
- Schedule writes are optimistic under a version (ADR 4.1.0001, ADR 4.4.0003). The settings table has
  no version column (migration 0006).
- The frontend already has the screen and a planned contract (`restaurant-hub-frontend`,
  `src/shared/api/planned.ts` › `SchedulingSettings`): `GET`/`PUT /api/v1/scheduling-settings`,
  `{calendar: {week_start, day_cutoff "HH:MM"}, validation: {...}, expected_version}`, answer with
  `version`, plus `notify_on_publish` (Stage 4.6, out of scope here).

## Decision

1. **Two routes, whole settings.** `GET /scheduling-settings` answers the stored settings with their
   `version`, or the domain defaults with `version: 0` when the tenant never wrote them (the defaults
   stay in one place, `_inputs.py`). `PUT /scheduling-settings` replaces the whole settings —
   calendar and validation together, as the single `SchedulingSettings` they already are — and
   answers like the `GET`. Both validate through the domain constructors (`OperationalCalendar`,
   `ValidationConfig`); no new policy or default.
2. **Optimistic version.** `expected_version` is the version the editor read (0 for "never
   written"). A different stored version is refused with `SchedulingSettingsVersionConflictError`
   (409, `expected_version` and `current_version` in the body, like the schedule conflict of ADR
   4.5.0002); a successful write answers `expected_version + 1`. The check is atomic in Postgres
   (`INSERT … ON CONFLICT DO NOTHING` for 0, `UPDATE … WHERE version = :expected` otherwise).
   Migration 0009 adds `version INTEGER NOT NULL CHECK (version >= 1)`.
3. **Port.** `ScheduleConfigRepository` gains `find_versioned_settings` (**L-CF2**: the stored
   settings of the asked tenant with their version ≥ 1, or `None`, never another tenant's; the
   settings equal `find_settings`) and `save_settings` (**L-CF3**: writes and returns the new version
   when `expected_version` matches the stored one — 0 when there is none —, otherwise raises the
   conflict with the current version and writes nothing; it never touches another tenant).
   `find_settings` and L-CF1 stay: the schedule use cases need no version.
4. **Access (delegated: owner-only for read and write).** Both routes require
   `manage_schedule_settings`, which only the owner holds. A manager does not read the screen; the
   evaluation results already carry each violation's mode. The `AccessGuard` port gains
   `authorize_tenant(actor, permission, *, tenant_id=None) -> AuthorizedTenantScope` — a separate
   operation, not an optional unit, so "tenant-wide" is said by the method and never inferred from a
   missing unit (**L-SG6**: only a tenant-wide permission is accepted; the scope confirms the tenant,
   the actor's when omitted, and carries the subject; an actor without tenant is denied). The
   `LocalAccessGuard` passes `unit_id=None` to identity's facade, whose `TENANT_WIDE_PERMISSIONS`
   already exempts the permission from the unit target (ADR 3.4.0008).

   > **Partially superseded (2026-12-27, issue #319): reading is for every restaurant role.**
   > The product owner decided that `GET /scheduling-settings` is read by every role of the
   > tenant (owner, manager, hr, employee) — the schedule screens of every role compute the week
   > from these settings, and with the owner-only read they fell back to the defaults (frontend
   > request #18, PR #318). The `GET` now requires `view_schedule_settings`, a **new tenant-wide
   > permission** held by every restaurant role and not by `platform_admin` (in the access
   > session the admin acts as owner, ADR 0.0.0029); it joins both `TENANT_WIDE_PERMISSIONS`
   > (identity's and scheduling's, L-SG6). The `PUT` keeps `manage_schedule_settings`,
   > owner-only. What changes against the text above: "owner-only for read", "a manager does not
   > read the screen" and the Consequence "Managers and HR get 403 on `GET`". The rest of §4
   > (`authorize_tenant`, L-SG6, `unit_id=None` to the facade) stands. Record:
   > [decision 319-perm](#decision-records). Declared consequences: the read is
   > restaurant-wide, so a manager or employee of another unit, or with no membership at all,
   > reads it too; and a terminated employee who logs in (ADR 3.5.0003 §3) reads it as well —
   > it is the first employee permission that does not go through the active staff record (note
   > of 2026-12-27 there; issue #259). The deny-by-default gate gains the allowlist
   > `ROTAS_DE_TODO_PAPEL_DO_RESTAURANTE` (employee 200, platform_admin 403). Append-only: the
   > body above was not edited.
5. **Forward only, as already decided.** The settings written apply from then on: a schedule created
   later is born on the written calendar; the next evaluation, of any schedule, uses the written
   validation; a stored schedule keeps the calendar it was born with (ADR 4.1.0009); a violation that
   exists only because the validation changed is shown and neither refuses nor asks on a publication
   that did not introduce it (ADR 4.3.0001). Nothing is migrated.
6. **Transition between calendars (delegated: declare it, do not fill it).** No transition period,
   no effective date. When the week start changes, the 1–6 days between the last schedule on the old
   calendar and the first day aligned to the new one cannot get a schedule; when the cutoff moves
   later, the hours between the old and the new cutoff on that boundary belong to no period; when it
   moves earlier, the last old and the first new schedule overlap by that many hours, and the cross-
   schedule policies (overlap, rest) still see both because evaluation reads the adjacent schedules
   (ADR 4.2.0002 §1). The client warns before saving a calendar change; the backend does not refuse
   it (the cutoff has no ceiling, Q5 of concept 4.1).
7. **No audit trail of the settings in v1 (delegated).** The schedule trail (ADR 4.4.0002) is per
   schedule, with a foreign key to it; the settings write records nothing but the version.
8. **`notify_on_publish` is not part of this contract.** It is Stage 4.6's. The top-level request
   stays permissive like the other scheduling requests (`schemas.py` decision 2), so a client that
   sends it is not refused — and nothing is stored; the response does not carry it.

   > **Superseded by [ADR 4.6.0001](4_6_0001-publication-emails-the-affected-staff-after-commit-when-the-restaurant-opts-in.md) §1 (2026-12-14):** `notify_on_publish` is now stored and carried by
   > both routes, strict and required on the PUT.

## Alternatives considered

- Transition period shorter than 7 days (fill the gap) — rejected for now: it relaxes the alignment
  invariant of the aggregate (`OperationalCalendar.is_aligned`, `Schedule.__post_init__`) and the
  weekly policies would count a short "week"; a domain change for a once-in-onboarding event. It is
  the follow-up if the pilot hits the gap.
- Effective date on the calendar — rejected: it still needs a short period to avoid the gap, and adds
  a second calendar to every read.
- Optional `unit_id` on `authorize` (staff's shape) — rejected: the ambiguity staff's port documents.
- Upsert without version (last write wins) — rejected: the issue asks for `expected_version`, and two
  owners editing would silently overwrite.
- `view_schedule` for `GET` (the frontend gates the screen on it) — rejected: it is unit-scoped, and
  the settings have no unit to name.

## Consequences

- One migration (0009) and two new port methods with their laws, proven against fake and Postgres.
- A calendar change can leave days or hours without a schedule; the owner sees it in the screen's
  warning, not in a refusal.
- Managers and HR get 403 on `GET /scheduling-settings` (the frontend gates the screen on
  `view_schedule`; it must gate it on `manage_schedule_settings`).
- No record of who changed the settings or when.

## Decision records

```
[decision:C] 319-perm — GET /scheduling-settings para todo papel do tenant: permissão nova ou uma que todos já detêm?
Escolha: permissão nova `view_schedule_settings`, tenant-wide (no TENANT_WIDE_PERMISSIONS de identity e no de scheduling), de owner, manager, hr e employee; platform_admin não; o PUT segue `manage_schedule_settings` · Alternativas: reaproveitar `view_own_schedule` (unit-scoped; pedida sem unidade nega manager/hr/employee no passo 4, e torná-la tenant-wide a faria ser as duas coisas e dispensaria a unidade em "minha escala"); autorizar só pelo tenant do token, sem permissão (forma do `GET /me`, ADR 0.0.0026, que vale quando o único alvo é o próprio ator — aqui o alvo é o restaurante) · Degrau (C): 1
Base: ADR 3.4.0006 §Decision 4 "A single permission cannot be both." · ADR 3.4.0008 §Decision 3 "The default stays fail-closed, and the exemption is per permission — never per role." · este ADR §Alternatives "`view_schedule` for `GET` … rejected: it is unit-scoped, and the settings have no unit to name." · `authorize_action.py` passo 4 (UnitScopeRequiredError para permissão fora de TENANT_WIDE_PERMISSIONS sem unidade, ator sem bypass)
Verificado: sustenta — evidence-verifier, 2026-12-27 (os quatro trechos e o mapa de papéis); completude pelo decision-reviewer, incorporada (desligado lê, alcance sem vínculo de unidade, notas nos ADRs 4.5.0001 e 3.5.0003, gate deny-by-default, frontend)
Configuração candidata: nenhuma · Reversível: sim (a permissão não é persistida; o mapa de papéis é código)
```

## References

- Issue #285; roadmap Stage 4.8; issue #106.
- ADR 4.1.0001, 4.1.0002, 4.1.0003, 4.1.0009, 4.2.0002, 4.3.0001, 4.4.0002, 4.4.0003, 4.5.0001,
  4.5.0002, 4.5.0003, 3.4.0008.
- `docs/domain/scheduling/shift-scheduling.md` §3.1 and §6 (dated note 2026-12-13).
