---
title: ADR 0.0.0032 — The owner changes the timezone of an existing unit through PATCH on the unit, the domain and a timezone-only write port
description: Architecture Decision Record
when-use: Reference before adding another editable field to a unit, before adding a write method to UnitRepository, or before changing how an existing unit is addressed over HTTP
keywords: [adr, identity, unit, timezone, iana, patch, repository, authorization, issue-236]
status: accepted
created_at: 2026-12-27
updated_at: 2026-12-29
adr_id: "0.0.0032"
decision: 'An owner changes the timezone of an existing unit through `PATCH /restaurants/{restaurant_id}/units/{unit_id}` with body `{"timezone": "<IANA key>"}` and gets the unit back (200, `UnitResponse`); `ChangeUnitTimezoneUseCase` authorizes `manage_tenant` on the path restaurant with the unit in the request, so another tenant, a foreign unit and a missing unit share the constant 403; the key is checked by `Unit.change_timezone`, the same check as `Unit.create` (422, nothing written); `UnitRepository.update_timezone(unit)` is an UPDATE by (restaurant, unit) that writes only the timezone and raises `UnitNotFoundError` when no row matches.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0032 — The owner changes a unit's timezone through PATCH on the unit

> ADRs are written and consumed in **English**, even when the rest of the project docs are in
> Portuguese. Short ADR (Nygard form): one written for an N2 change of
> `docs/COMO-TRABALHAMOS.md` §1 (issue #236: domain, port and HTTP contract).

## Status

`accepted` — the scope (who, which permission, domain path, write port, 422 and 403 bands) is the
issue's; the route shape was left open by the issue ("`PATCH …` is the candidate") and closed by
convention (below). The number was checked free on every branch of `origin` on 2026-12-27.

## Context

- [ADR 4.1.0005](./4_1_0005-unit-timezone-owned-by-identity.md) makes the timezone a unit setting.
  Issue #198 added `Unit.timezone`, settable only at creation; units created before migration
  `0007` all hold the default. Fixing one needed manual SQL, which bypasses the IANA check that
  lives in `Unit.create`.
- `UnitRepository` had only `add`, `find_by_id` and `list_by_restaurant`. `Unit` is a frozen
  dataclass whose constructor does not check the key (rehydration must not fail when the tzdata
  drops a name — second note of ADR 4.1.0005).
- Identity's only precedent for a narrow write is `UserRepository.set_password_hash` (an UPDATE
  of one column, `rowcount == 0` → not found). Staff's precedent for editing one attribute of an
  existing resource is `PATCH /job-functions/{id}` with a body of what changes.

## Decision

1. **Route.** `PATCH /restaurants/{restaurant_id}/units/{unit_id}`, body
   `ChangeUnitTimezoneRequest {timezone: str}` (required), response the existing `UnitResponse`
   with status 200. `[decision:C]` PATCH applies a partial modification to the identified resource
   (RFC 5789 §2), the unit is addressed exactly as it is created (child of the path restaurant,
   ADR 0.0.0005: the restaurant is the resource), and the project already edits one attribute
   that way (`PATCH /job-functions/{id}`). A new optional field (e.g. `name`) can join the body
   later without breaking clients.
2. **Authorization.** `ChangeUnitTimezoneUseCase` is *affected* in the ADR 0.0.0020 inventory: its
   first statement is `authorize_requirement(..., {manage_tenant}, tenant_id=restaurant_id,
   unit_ids=(unit_id,))`, and the route authorizes the same before the body is used. Putting the
   unit in the request makes step 5 of `AuthorizeActionUseCase` check the (restaurant, unit) pair,
   so a foreign or missing unit is the same constant 403 as another tenant (ADR 2.4.0001 §5).
3. **Domain.** `Unit.change_timezone(timezone) -> Unit` returns a new entity after the same
   membership check as `Unit.create` (one helper, `_assert_iana_key`). The check looks at the new
   key only: a unit stored with a key the current base no longer has stays readable and can move
   off it.
4. **Port.** `UnitRepository.update_timezone(unit: Unit) -> None`: UPDATE (not upsert) addressed
   by `(restaurant_id, id)`, writing only the timezone; no row → `UnitNotFoundError`, nothing
   written. It takes the entity, not a bare string, so the key written is one that went through
   `Unit.change_timezone`. Fake and Postgres share the contract suite.

## Alternatives considered

- `PUT` on the unit with the full representation — rejected: the client would have to resend
  `name` to change the timezone, and a stale name would overwrite a newer one.
- A sub-resource (`PUT /restaurants/{id}/units/{unit_id}/timezone`) — rejected: no precedent in
  the project, and it multiplies routes per field.
- A generic `UnitRepository.update(unit)` writing every mutable column — rejected for now: the
  only change path is the timezone, and writing `name` too would invite lost updates once a rename
  exists. A second editable field adds its own write or widens this one by decision.
- Authorizing only the tenant and checking the unit in the use case — rejected: a missing unit
  would answer 404 while a foreign one answers 403, reopening the enumeration oracle.

## Consequences

- No migration (the `units.timezone` column exists since `0007`) and no new error class (every
  exception was already in identity's error map).
- The OpenAPI gains one operation and one schema; the frontend's `openapi.snapshot.json` and
  generated types are refreshed by the frontend when it builds the unit screen.
- Changing a unit's timezone does not touch stored schedules: shift bands are wall-clock times
  (ADR 4.4.0001). If that needs a rule, it is scheduling's.

## References

- Issue #236; PR #232 (issue #198); ADR 4.1.0005 and its notes; ADR 0.0.0020 (note of 2026-12-27);
  ADR 2.4.0001 §5; ADR 0.0.0005.
- RFC 5789, *PATCH Method for HTTP*, §2 — https://www.rfc-editor.org/rfc/rfc5789#section-2.

## Nota — o nome entra no mesmo `PATCH` (issue #451)

**2026-12-29.** O campo previsto em §Decision 1 chegou: o corpo é `UpdateUnitRequest {name?, timezone?}`, com
ao menos um dos dois, e campo ausente ou `null` mantém o gravado. O use case passou a se chamar
`UpdateUnitUseCase`. Das duas saídas deixadas em §Alternatives considered, vale a primeira: o nome tem a
sua escrita, `UnitRepository.update_name`, com o endereço e a recusa de `update_timezone`. As duas correm na
mesma unidade de trabalho, e trocar o nome não desfaz uma troca de fuso feita ao mesmo tempo por outra
pessoa. O nome novo tem até 120 caracteres, conferidos por `Unit.create` e `Unit.rename`, e não pelo
construtor: um nome gravado antes do teto continua legível, como a chave que sai da base IANA. Nota
*append-only*; o corpo acima não foi editado.
