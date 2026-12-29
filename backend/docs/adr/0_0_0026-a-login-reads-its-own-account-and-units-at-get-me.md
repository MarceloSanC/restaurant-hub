---
title: ADR 0.0.0026 — A login reads its own account, restaurant and visible units at `GET /me`; "my schedule" stays per unit
description: Architecture Decision Record
when-use: Reference before adding a route that answers about the authenticated actor itself, before composing "my schedule" across units, before listing a restaurant's units, or before changing which units a login is told it has
keywords: [adr, identity, me, my-units, my-schedule, unit-visibility, deny-by-default, facade-only, issue-258]
status: accepted
created_at: 2026-12-02
updated_at: 2026-12-02
adr_id: "0.0.0026"
decision: 'Identity serves `GET /me` (any authenticated login, no permission): the account read from the database by the token subject, its restaurant and the units of its tenant it sees under the identity visibility rule (`User.can_view_unit`: the owner every unit of its tenant, manager/hr/employee their memberships; platform_admin has no tenant and gets none), sorted by name then id. A token whose tenant claim no longer matches the stored account is denied, as in every other route. The use case `GetMyAccountUseCase` is driven by the route, not by the facade, enters the ADR 0.0.0020 inventory as a named exclusion (the token is the authority, the only target is the actor) and is guarded by reach: only the identity router and the composition root import it. `UnitRepository` gains `list_by_restaurant`. No composed "my schedule" route: the client calls `GET /units/{unit_id}/my-schedule` once per unit it got from `GET /me`.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0026 — A login reads its own account and units at `GET /me`

> ADRs are written and consumed in **English**, even when the rest of the project docs are in Portuguese.

## Status

`accepted` — decided in issue #258 (standalone issue derived from Stage 4.5, hence the `0.0`
prefix — CONVENTIONS §1, "ADR global"). The sponsor delegated P forks to the implementing
session, which takes the recommended option:

```
[decision] P delegado — sem rota composta de "minha escala" nesta issue, motivo: a primitiva por
unidade (`GET /units/{unit_id}/my-schedule`) já devolve só os turnos dos registros do próprio
login, e com `GET /me` o login descobre as unidades; o critério de aceite da #258 fecha com as
duas. A rota composta exigiria uma leitura nova atravessando BCs (scheduling perguntando a
identity as unidades do ator, ou staff listando registros por login entre unidades — D-USERID da
4.4) e é aditiva depois, quando um consumidor medir o custo das N chamadas.
```

The number was checked free on `develop`, on every remote branch and in every open worktree on
2026-12-02.

**Re-addresses** ADR 4.5.0003 §Decision 3 ("Declared limit: no route returns a login its own
units yet, so #258 is a prerequisite of a pilot with employees"): the route now exists; the
composed route stays out, as that ADR's Alternative C, and gets its own issue (#272).
**Diverges from** concept 4.3 divergence 10 on two points, declared: the owner gets every unit of
its tenant, not only its memberships (it has none — provisioning and invitation write the owner
with no membership, `provision_restaurant.py`, `invite_owner.py`), and the units reach the edge by
a read, not by the token or the session (Alternative D). **Adds** one entry to the inventory of
ADR 0.0.0020 and one row to the route table of ADR 0.0.0005 (append-only dated notes there).

## Context

- **The token carries the subject and the tenant, not the units** (`AccessPrincipal`,
  `facade.py`). Every staff and scheduling route is addressed by `unit_id`, so a login that does
  not already know its units cannot reach them; the frontend keeps a local directory of units as
  a stopgap (`restaurant-hub-frontend`, `docs/backend-requests.md` request #1, "`GET /me` →
  usuário, restaurante e unidades visíveis (com nome)").
- **Concept 4.3 divergence 10 already named the source:** "A fonte das unidades é a lista de
  vínculos (memberships) do ator em identity [...] e vínculo de acesso não implica registro na
  unidade (o use case devolve vazio onde não há registro)."
- **Identity's visibility rule lives in the entity.** `User.can_view_unit` answers per unit: the
  owner sees every unit of its tenant without membership, manager/hr/employee only their
  memberships, `platform_admin` any unit (it has no tenant; domain doc
  `tenancy-and-access.md`). ADR 0.0.0020 §Decision 3: "no
  access rule is evaluated outside `AuthorizeActionUseCase` and the `User` entity".
- **`UnitRepository` has only `add` and `find_by_id`.** The owner's units cannot be listed
  without a new read: provisioning and the owner invitation write the owner with no membership
  (`users.add(owner, …, ())`), and `CreateUnitUseCase` creates none.
- **Every non-public route answers 403 to an `employee`** in the deny-by-default gate
  (`tests/e2e/test_deny_by_default.py`). A route about the actor itself has no permission to
  refuse.

## Decision

1. **`GET /me` in identity** (the BC that owns accounts, restaurants, units and memberships; no
   new cross-BC edge). Any authenticated login; no path, query or body parameter — the subject
   is the token's (ADR 0.0.0005 clause 1). Response 200:

   ```json
   {"user_id": "…", "email": "…", "role": "employee",
    "restaurant": {"id": "…", "name": "…"},
    "units": [{"id": "…", "name": "…", "timezone": "America/Sao_Paulo"}]}
   ```

   `restaurant` is `null` for `platform_admin`. No `Cache-Control` beyond the API default.
2. **The units are the units of the login's tenant that it sees**, decided by
   `User.can_view_unit` over the tenant's units and the login's memberships: owner → every unit
   of its tenant; manager, hr, employee → their memberships. `platform_admin` → none: the use
   case lists **the tenant's** units, and it has no tenant. This narrows, for this route only,
   the domain rule that `platform_admin` sees any unit: `GET /me` answers "where do I work",
   and a platform operator works in no restaurant (listing the platform's restaurants is the
   frontend's request #5, not this route). Sorted by `name`, then `id`, in the use case (Python order; the port
   promises no order). A unit listed does **not** mean the login has an employee record there:
   "my schedule" answers empty where it has none (concept 4.3 divergence 10).
3. **`GetMyAccountUseCase`** reads the user by the token subject, its memberships, its
   restaurant and the tenant's units. A subject that no longer exists raises
   `InvalidAccessTokenError` (401), the translation `authorize_at_boundary` already applies to
   the same case. The command also carries the token's tenant claim, and a claim that does not
   match the stored account raises `TenantNotVisibleError` (403) — the denial
   `AuthorizeActionUseCase` step 3 gives every other route (ADR 0.0.0005: "A token whose tenant
   no longer matches the stored user is denied"). The data returned is the stored account's.
4. **Named exclusion in the ADR 0.0.0020 inventory**: "the verified token is the authority; the
   only target is the actor itself". The command carries the token's subject and tenant claim
   and nothing else, so there is no declared target to authorize. It is **not** facade-only:
   its driver is the HTTP route, and the facade does not expose it. Because the use case trusts
   its caller to fill the command from a verified token, its **reach** is guarded like the
   facade-only ones (ADR 0.0.0020, CA14 of Stage 2.7): a sweep in
   `test_use_cases_authorize.py` fails if any module other than the identity router and the
   composition root imports it. A second driver enters by decision, with its own authorization,
   never by drift.
5. **`UnitRepository.list_by_restaurant(restaurant_id) -> tuple[Unit, ...]`**: every unit of
   that restaurant, none of another, no order promised; unknown restaurant → empty. No index on
   `units.restaurant_id`: the only index touching that column is `uq_units_id_restaurant (id,
   restaurant_id)`, led by `id`, so the read scans the platform's whole `units` table. With no
   production data the volume is not measured; the index is the candidate when it is.
6. **Deny-by-default gate**: a new allowlist `ROTAS_DO_PROPRIO_ATOR`, frozen by an exact-set
   test, with a reason per entry, no dead entry, and a positive leg (an `employee` gets 200).
   These routes stay in the 401 leg and leave only the 403 leg.
7. **No composed "my schedule"** (P delegated, Status). The client composes `GET /me` with
   `GET /units/{unit_id}/my-schedule`.

## Alternatives considered

### Alternative A — Units from staff (records of the login across units)
- **Pros:** answers "where do I have shifts" exactly, including the frontend's request #17.
- **Cons:** a new staff port method and a new facade edge (D-USERID of concept 4.4, with its
  index); the owner and the manager who do not work shifts would get no unit at all, and they
  need the list to reach the editor.
- **Why rejected:** concept 4.3 divergence 10 already chose identity's memberships; a unit
  without a record answers empty, which is correct.

### Alternative B — Compose "my schedule" across units now (`GET /me/schedule`)
- **Why rejected:** P delegated (Status); additive later.

### Alternative C — A permission `view_own_account` granted to every role
- **Cons:** a permission every role holds decides nothing; it would only make the 403 leg pass.
- **Why rejected:** the token is the authority, as for `/auth/logout`.

### Alternative D — Units in the access token
- **Cons:** a membership change would wait for the token to expire; the token grows with the
  units of an owner.
- **Why rejected:** identity re-reads the database on every access decision (ADR 2.2.0002); the
  list should come from the same place.

### Alternative E — Filter memberships in the use case, list the tenant only for the owner
- **Cons:** reimplements the visibility rule (which role bypasses) outside the entity.
- **Why rejected:** ADR 0.0.0020 §Decision 3.

## Consequences

### Positive
- A login reaches its units by the API; the frontend can drop its local unit directory
  (requests #1 and #2 of `backend-requests.md`).
- The visibility rule keeps one copy (`User.can_view_unit`).

### Negative
- A login with several units calls "my schedule" once per unit.
- `GET /me` does not say in which units the login has an employee record (frontend request
  #17); "my schedule" answers empty where it has none.
- One sequential scan of the platform's `units` table per call (no index on `restaurant_id`).
- A second driver importing the use case could read any account by id; the reach sweep is what
  stops it, not the use case.

## Decision records

```
[decision:C] 258-D1 — Quais unidades o login "tem"
Escolha: as que ele enxerga pela regra de visibilidade de identity (`User.can_view_unit`: dono todas do tenant; gerente, RH e funcionário os vínculos; platform_admin nenhuma) · Alternativas: os registros de staff do login (D-USERID); só os vínculos, também para o dono · Degrau (C): 1
Base: concept 4.3 §1 divergência 10 "A fonte das unidades é a lista de vínculos (memberships) do ator em identity" · `user.py` › `User.can_view_unit` (o dono faz bypass do vínculo); o dono não tem vínculo (`provision_restaurant.py`, `invite_owner.py` › `users.add(owner, …, ())`), daí a divergência declarada no Status
Verificado: parcial→corrigido — evidence-verifier, 2026-12-02: a divergência 10 e `can_view_unit` sustentam; o vínculo do dono voltou parcial (ele não tem vínculo nenhum) e o Contexto foi corrigido; completude pelo decision-reviewer, incorporada (platform_admin, divergência declarada)
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] 258-D2 — `GetMyAccountUseCase` autoriza o próprio alvo?
Escolha: não; exclusão nomeada no inventário do ADR 0.0.0020 ("o token verificado é a autoridade; o único alvo é o próprio ator"), sujeito inexistente ⇒ 401, tenant do token diferente do gravado ⇒ 403, alcance vigiado (só o router de identity e o composition root o importam) · Alternativas: permissão nova concedida a todo papel; exclusão sem guarda de alcance · Degrau (C): 2
Base: ADR 0.0.0020 §Decision 5 "Exclusions are named, never implicit." · `authorize_action.py` › `authorize_at_boundary` "um token cujo sujeito sumiu é credencial inválida, não recurso ausente"
Verificado: sustenta — evidence-verifier, 2026-12-02 (ADR 0.0.0020 §Decision 3 e §Decision 5, `authorize_at_boundary`); a guarda de alcance e o 403 de tenant entraram pelo decision-reviewer
Configuração candidata: nenhuma · Reversível: sim
```

```
[decision:C] 258-D3 — Forma da leitura das unidades do tenant
Escolha: `UnitRepository.list_by_restaurant`, sem ordem, filtrada no use case por `User.can_view_unit` e ordenada por (nome, id) · Alternativas: `find_by_id` por vínculo (não serve ao dono); ordem no SQL · Degrau (C): 1
Base: ADR 0.0.0020 §Decision 3 "no access rule is evaluated outside `AuthorizeActionUseCase` and the `User` entity"
Verificado: sustenta — evidence-verifier, 2026-12-02 (ADR 0.0.0020 §Decision 3); trecho reconferido na auditoria da #258 (ADR 0.0.0020 §Decision 3, item 3); o custo real do scan (único índice `uq_units_id_restaurant`, liderado por `id`) entrou pelo decision-reviewer
Configuração candidata: índice em `units.restaurant_id` quando medido · Reversível: sim
```

## References

- Issues #258 and #272; ADR 4.5.0003 §Decision 3 and Alternative C; concept 4.5 §7 D-OWN; concept 4.3 §1
  divergence 10; concept 4.4 §7 D-USERID
- ADR 0.0.0005 (clause 1; "A token whose tenant no longer matches the stored user is denied"); ADR 0.0.0014; ADR 0.0.0020 §Decision 3, §Decision 5 and §Inventory; ADR 2.2.0002
- `restaurant-hub-frontend` `docs/backend-requests.md` requests #1, #2 and #17

## Nota — a fachada passa a dirigir `GetMyAccountUseCase`

**2026-12-28 — Stage 8.2 (issue #399, [ADR 8.2.0001](./8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md) §5).** O segundo driver do use case entrou
por decisão: `IdentityVisibleUnitsFacade` devolve ao hub só as unidades que o ator enxerga (id, nome e
fuso). A autorização própria que o ADR 0.0.0020 pede é a emissão: a fachada recusa ator que identity
não emitiu, e o sujeito e o restaurante saem dele. A guarda de alcance em
`test_use_cases_authorize.py` ganhou a fachada, e só ela. Nota *append-only*; o corpo acima não foi
editado.
