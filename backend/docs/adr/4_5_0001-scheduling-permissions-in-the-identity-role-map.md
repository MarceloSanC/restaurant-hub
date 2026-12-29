---
title: ADR 4.5.0001 — The scheduling permissions enter identity's Permission enum and role map, view_own_schedule is held by every restaurant role, and the tenant-wide manage_schedule_settings is owner-only
description: Architecture Decision Record
when-use: Reference before granting a scheduling permission to a role, before adding a route that requires one, before Stage 4.8 consumes the configuration permission, or when the who-creates-whom matrix of identity changes
keywords: [adr, scheduling, identity, rbac, permission, role-map, tenant-wide, view_own_schedule, manage_schedule_settings]
status: accepted
created_at: 2026-11-23
updated_at: 2026-12-28
adr_id: 4.5.0001
decision: 'Permission gains view_schedule, manage_schedule and view_own_schedule (unit-scoped) and manage_schedule_settings (tenant-wide); owner holds all four, manager the three unit-scoped, hr view_schedule and view_own_schedule, employee view_own_schedule, platform_admin none; manage_schedule covers edit, evaluate, acknowledge and publish; hr can no longer create or invite a manager, by the existing rule that a creator must hold every permission of the created role.'
context_stage: 4.5-scheduling-http
bounded_context: scheduling
---

# ADR 4.5.0001 — Scheduling permissions in the identity role map

> ⚠️ **Note (2026-12-02):** §Decision 6 ("hr no longer creates or invites a manager"), its
> Consequences/Negative bullet and the last clause of the frontmatter `decision` were **reversed** by
> a sponsor decision (issue [#269](https://github.com/MarceloSanC/restaurant-hub/issues/269)): hr
> creates and invites a manager again, still without `manage_schedule`. See the dated note at the
> end; the body is not edited.

> ADRs are written and consumed in **English**, even when the rest of the project docs are in Portuguese.

## Status

`accepted` — 2026-11-23 (Stage 4.5, issue #254). Three of the choices below were product forks
(class P) that the sponsor delegated to the implementing session; each records the option taken
and why.

## Context

ADR 4.1.0004 fixed three unit-scoped families of scheduling capability — **read**, **manage**,
**own** — and who holds each (hr reads its member units; manager and owner read and manage;
employee gets "own"; platform_admin nothing). It left to Stage 4.5 the names, whether "save" and
"edit" are one permission, and whether the tenant-wide configuration needs its own permission
(ADR 4.1.0004 › "are gaps for the Stage 4.5 concept"). Stage 4.3 already put the three values in
scheduling's port as strings (`access_guard.py` › `PERMISSION_VIEW_SCHEDULE`,
`PERMISSION_MANAGE_SCHEDULE`, `PERMISSION_VIEW_OWN_SCHEDULE`), and decided save = edit (concept 4.3
D-PERM). The roadmap asks 4.5 to decide and record the configuration permission that Stage 4.8
consumes (`roadmap.md` §Stage 4.8 › `contratos_consumidos`).

Two existing identity rules interact with any new permission:

- `required_permissions_for_role` — whoever creates a user of role R must hold `manage_users`
  **and** every permission R holds ("não se concede o que não se detém", concept 2.4 §5 rule 4).
- The frozen who-creates-whom matrix (`test_matriz_de_quem_cria_quem_nao_regride`) asserts that no
  vocabulary growth changes who can create whom.

## Decision

1. **Four new `Permission` members**: `VIEW_SCHEDULE = "view_schedule"`,
   `MANAGE_SCHEDULE = "manage_schedule"`, `VIEW_OWN_SCHEDULE = "view_own_schedule"` (unit-scoped)
   and `MANAGE_SCHEDULE_SETTINGS = "manage_schedule_settings"`, which joins
   `TENANT_WIDE_PERMISSIONS` (ADR 3.4.0008: the target is the restaurant, not a unit).
2. **`manage_schedule` is one permission for edit, evaluate, acknowledge `warn` and publish.**
   Under F1 every saved change is the live schedule (ADR 4.1.0001), so "save" and "edit" are the
   same act.
3. **Role map additions**: owner — all four; manager — `view_schedule`, `manage_schedule`,
   `view_own_schedule`; hr — `view_schedule`, `view_own_schedule`; employee — `view_own_schedule`;
   platform_admin — none.
4. **`view_own_schedule` is held by every restaurant role** (P delegated — all restaurant roles).
   Managers and owners who work shifts got a login link in Stage 3.10 precisely to see "my
   schedule"; and without it identity's create and invite routes would stop managers, hr and owners
   from creating employees, whose role now holds the permission. Staff's login creation (R17) goes
   through the facade, which skips the rule (ADR 2.7.0001 §Decision 5); there the risk is the
   opposite one, and it is closed by a property test: every role holding `manage_staff` and
   `manage_users` (R17's requirement) holds what `employee` holds.
5. **`manage_schedule_settings` is owner-only** (P delegated — owner only). The configuration is
   restaurant-wide, and a manager sees only its member units (ADR 2.1.0001, axis B): granting it
   would let a manager change the rule of units it cannot see — and, the permission being
   tenant-wide, widening it to the manager would grant exactly that reach, so widening needs a new
   sponsor decision. While only the owner holds it, the `TENANT_WIDE_PERMISSIONS` entry changes no
   access decision (the owner already bypasses the unit, ADR 3.4.0008); it classifies the target, the
   restaurant, which is the set's criterion. No route requires it in Stage 4.5; Stage 4.8 consumes
   it, extends the scheduling guard port with a restaurant-wide target (an application port change)
   and decides who reads the configuration.
6. **hr no longer creates or invites a manager** (P delegated — accept the consequence). The
   creation rule now requires `manage_schedule` to create a manager, and hr does not hold it. The
   frozen matrix gets a new dated baseline that differs from the old one only in that cell. This is
   the first vocabulary growth that does not make the requirement "stricter only on permissions the
   creator gained in the same act": hr does not gain `manage_schedule`. The `role.py` comment that
   manager and hr "coincide in identity" is rewritten — they coincide on identity's and staff's
   permissions and diverge on the schedule.

## Alternatives considered

### Alternative A — `view_own_schedule` only for employee
- **Pros:** narrowest literal reading of ADR 4.1.0004 §Decision 4.
- **Cons:** manager, hr and owner could no longer create employees (they would not hold the
  employee's permission); the manager who works shifts and was linked in Stage 3.10 would not see
  "my schedule".
- **Why rejected:** breaks user creation and the purpose of Stage 3.10.

### Alternative B — exclude scheduling permissions from `required_permissions_for_role`
- **Pros:** keeps the who-creates-whom matrix untouched (hr keeps creating managers).
- **Cons:** hr would create an account that manages the schedule, a power hr itself does not
  hold — the escalation the rule exists to close, and against the sponsor's "only the manager or
  owner touches the schedule" (ADR 3.4.0006 §1, kept by ADR 4.1.0004 §Decision 2).
- **Why rejected:** fail-closed (ADR 2.2.0002).

### Alternative C — `manage_schedule_settings` for owner and manager (precedent `MANAGE_JOB_FUNCTIONS`)
- **Pros:** follows the job-function catalogue precedent (ADR 3.4.0008).
- **Cons:** the catalogue only names functions; the configuration changes what blocks and what
  warns in every unit, and when the operational day starts.
- **Why rejected:** fail-closed; additive to widen later.

### Alternative D — leave the configuration permission to Stage 4.8
- **Pros:** no member without a consumer today.
- **Cons:** Stage 4.8 would deliver in identity, and the roadmap assigns the decision here.
- **Why rejected:** the roadmap (`roadmap.md` §Stage 4.8) and ADR 4.1.0004 put the decision in 4.5.

### Do nothing
Not applicable: no scheduling route can be authorized without the enum members.

## Consequences

### Positive
- The three families of ADR 4.1.0004 become observable, per role, in a totality-tested map.
- The creation rule covers the new permissions with no second table.

### Negative
- hr loses the ability to create or invite managers. An owner or manager has to do it.
- `manage_schedule_settings` has no consumer until Stage 4.8.

### Neutral / trade-offs accepted
- A terminated employee whose account remains still authenticates; "my schedule" reads only active
  linked records and answers empty (ADR 3.5.0003 §3). The account-deactivation trigger of ADR
  3.5.0003 §5 is re-addressed to an identity issue (concept 4.5 §7 D-DEACT).

## Implementation notes

- Files: `features/identity/domain/value_objects/{permission,role}.py`; the docstring of
  `features/identity/application/facade.py` (property 3); tests `test_role_permission.py`,
  `test_http_dependencies.py` (matrix baseline and the R17 pin, rewritten as "every role holding
  `manage_staff` and `manage_users` holds what an employee holds").
- Dated notes on ADR 3.4.0006, ADR 4.1.0004, ADR 3.5.0003 and ADR 2.7.0001 (and on ADR 4.3.0002 for the port change of ADR 4.5.0003).
- Concept: [`../stages/4.5-scheduling-http/concept.md`](../stages/4.5-scheduling-http/concept.md) §7
  D-PERM, D-OWNALL, D-CONFIG, D-CREATE.

## References

- [ADR 4.1.0004](./4_1_0004-hr-reads-schedules-in-member-units.md),
  [ADR 3.4.0006](./3_4_0006-staff-rbac-two-permissions-and-hr-parity.md),
  [ADR 3.4.0008](./3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md),
  [ADR 2.1.0001](./2_1_0001-identity-aggregates-and-membership.md),
  [ADR 2.2.0002](./2_2_0002-authorization-two-axes-fail-closed.md),
  [ADR 4.1.0001](./4_1_0001-every-saved-change-is-the-live-schedule.md),
  [ADR 3.5.0003](./3_5_0003-termination-revokes-sessions-account-remains.md)

## Nota — §Decision 6 revertida: o `hr` volta a criar e convidar `manager`

**2026-12-02 — issue [#269](https://github.com/MarceloSanC/restaurant-hub/issues/269), decisão do
sponsor.** O RH volta a criar e convidar gerente (`POST /users`, `POST /users/invitations`), e
**não** ganha `manage_schedule`: mexer na escala continua só do gerente e do dono (ADR 3.4.0006 §1).
A §Decision 6 e o item de Consequences/Negative ("hr loses the ability to create or invite
managers") deixam de valer; o corpo acima não foi editado.

**Forma.** `required_permissions_for_role` subtrai do papel alvo uma isenção nomeada,
`GRANTABLE_WITHOUT_HOLDING = {manage_schedule}`
(`features/identity/application/ports/out/action_authorizer.py`): criar `R` exige
`{manage_users} | (R.permissions - GRANTABLE_WITHOUT_HOLDING)`. A matriz congelada de quem cria quem
(`test_matriz_de_quem_cria_quem_nao_regride`) volta, célula a célula, à baseline anterior à 4.5
(`hr -> {employee, hr, manager}`). O pino de R17 (CA15 da 4.5) segue medido por
`required_permissions_for_role(EMPLOYEE)`, que a isenção não altera (`employee` não detém
`manage_schedule`).

```
[decision:C] D-269-EXEMPT — Que forma dá ao hr a criação de manager sem lhe dar manage_schedule?
Escolha: isenção nomeada GRANTABLE_WITHOUT_HOLDING = {manage_schedule}, lista explícita travada por teste · Alternativas: excluir as quatro permissões de escala (forma sugerida pela auditoria da 4.5; inclui manage_schedule_settings); excluir as três unit-scoped (família derivada menos TENANT_WIDE_PERMISSIONS); dar manage_schedule ao hr (vetado pelo sponsor) · Degrau (C): 2
Base: ADR 4.5.0001 §Decision 5 "widening it to the manager would grant exactly that reach, so widening needs a new sponsor decision" · ADR 3.4.0006 §1 "Apenas o gerente ou dono pode mexer na escala." · ADR 3.4.0008 §5 (conjunto de permissões com lista esperada explícita, ato revisado)
Verificado: parcial→corrigido — evidence-verifier 2026-12-02; a citação do ADR 2.2.0002 ("fail-closed by construction") fala do guard, não da regra de criação, e saiu da base
Configuração candidata: nenhuma · Reversível: sim (constante de um membro; o teste de lista explícita reprova qualquer mudança)
```

Hoje as três formas dão a mesma matriz; a escolha discrimina no futuro, e é a fail-closed: com a
família isenta, alargar `manage_schedule_settings` ao `manager` na Stage 4.8 (decisão que §Decision 5
reserva ao sponsor) faria o `hr` criar quem a detém sem que ninguém o decidisse; com a lista, a matriz
congelada reprova e a pergunta volta à mesa.

**Consequência declarada.** Quem cria a conta escolhe a senha (`/users`) ou o e-mail (convite); o
`hr` pode, portanto, montar uma conta `manager` nas unidades de que é membro. É o risco que a
Alternativa B acima descrevia; a decisão do sponsor de 2026-12-02 o assume. Limitá-lo (por exemplo,
só convite para papéis com `manage_schedule`, com o e-mail confirmado pelo dono) seria decisão de
produto nova, registrada como finding na issue #269.

**Também revisados:** nota datada no ADR 3.4.0006 e no ADR 2.4.0003 (a isenção é exceção declarada ao
§2 de lá); doc de domínio `docs/domain/identity/tenancy-and-access.md`; concept 4.5 §7 D-CREATE;
comentário de `role.py`.

## Nota — a leitura da configuração é de todo papel do restaurante

**2026-12-27 — issue #319 (decisão do dono do produto).** O mapa ganha uma quinta permissão de
escala, `view_schedule_settings`, **tenant-wide** (entra em `TENANT_WIDE_PERMISSIONS`), de `owner`,
`manager`, `hr` e `employee`; `platform_admin` fica sem ela. O §Decision 5 continua valendo para
**gravar**: `manage_schedule_settings` segue só do `owner`. Quem cria quem não muda — todo papel
do restaurante detém a permissão nova — e `GRANTABLE_WITHOUT_HOLDING` segue `{manage_schedule}`.
O resumo do mapa no `decision` acima ("employee view_own_schedule") fica, portanto, incompleto:
o `employee` detém também `view_schedule_settings`. Base e alternativas:
[ADR 4.8.0001](./4_8_0001-scheduling-settings-are-written-forward-only-under-a-version.md) §4
(nota de supersessão parcial) e §Decision records. Nota *append-only*; o corpo acima não foi
editado.

## Nota — a isenção nomeada ganha `deactivate_users`

**2026-12-28 — issue #259 ([ADR 0.0.0036](./0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) §3).** Onde as
notas acima dizem `GRANTABLE_WITHOUT_HOLDING = {manage_schedule}`, leia-se
`{manage_schedule, deactivate_users}`. As permissões de escala e a matriz de quem cria quem não
mudam.

## Nota — a isenção ganha `manage_products`

**2026-12-28 — Stage 9.1 (issue #340), provisória.** `GRANTABLE_WITHOUT_HOLDING` passa a
`{manage_schedule, manage_products}`: o `manager` detém a permissão nova e o `hr` não, e sem a
isenção o `hr` deixaria de criar `manager`. A decisão de 2026-12-02 cobre só `manage_schedule`; a
extensão foi aplicada por ser reversível e **espera resposta do sponsor**. É a primeira tenant-wide
isenta, por nome. Base e consequência:
[ADR 9.1.0002](./9_1_0002-manage-products-for-owner-and-manager.md). Nota *append-only*; o corpo
acima não foi editado.

## Nota — a isenção ganha `manage_stock`

**2026-12-28 — Stage 9.2 (issue #341).** O `manager` passou a deter `manage_stock`, que o `hr` não
detém, e a lista `GRANTABLE_WITHOUT_HOLDING` passou a `{manage_schedule, manage_stock}` para manter a
decisão da issue #269: o `hr` segue criando `manager`. A frase "segue `{manage_schedule}`" da nota
anterior vale até esta data. Base e alternativas:
[ADR 9.2.0002](./9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md) §3. Nota
*append-only*; o corpo acima não foi editado.

## Nota — a isenção ganha `manage_sales`

**2026-12-28 — Stage 10.1 (issue #353).** O `manager` passou a deter `manage_sales` (ver o faturamento
e importar a venda), que o `hr` não detém; a isenção a inclui, em caráter provisório, para o `hr` seguir criando `manager`: a decisão do sponsor
não a cobre.
A lista vigente é a de `GRANTABLE_WITHOUT_HOLDING`, no código. Base:
[ADR 10.1.0003](./10_1_0003-manage-sales-for-owner-and-manager-per-unit.md) §2. Nota *append-only*; o
corpo acima não foi editado.

## Nota — a isenção ganha `manage_tables`

**2026-12-28 — Stage 11.1 (issue #354).** O `manager` detém `manage_tables` e o `hr` não, e a
permissão entra em `GRANTABLE_WITHOUT_HOLDING` pela mesma razão das notas acima: o `hr` segue criando
`manager`. É por unidade. A outra permissão nova, `operate_ordering`, é de todo papel do restaurante,
inclusive do `employee`, e não precisa de isenção. Base:
[ADR 11.1.0002](./11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md)
§3. Nota *append-only*; o corpo acima não foi editado.

## Nota — a isenção ganha `manage_deliveries`

**2026-12-28 — Stage 12.2 (issue #355).** O `manager` passou a deter `manage_deliveries`, que o `hr`
não detém, e ela entra em `GRANTABLE_WITHOUT_HOLDING` para o `hr` seguir criando `manager` (issue
#269). É por unidade. Base:
[ADR 12.2.0001](./12_2_0001-one-unit-permission-and-the-unit-calendar-day.md) §1. Nota
*append-only*; o corpo acima não foi editado.

## Nota — a isenção ganha `view_hub`

**2026-12-28 — Stage 8.2 (issue #399).** O `manager` passou a deter `view_hub` (os painéis do hub), que
o `hr` não detém, e ela entra em `GRANTABLE_WITHOUT_HOLDING` para o `hr` seguir criando `manager`
(issue #269). É por unidade. Base: [ADR 8.2.0001](./8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md) §1. Nota *append-only*; o corpo acima não foi
editado.
