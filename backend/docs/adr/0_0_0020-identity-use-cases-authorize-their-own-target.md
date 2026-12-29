---
title: ADR 0.0.0020 — Identity use cases that act for an actor authorize their own target, and the rule becomes transversal
description: Architecture Decision Record
when-use: Reference before adding or changing an identity use case that creates, invites or provisions an account, a restaurant or a unit; before adding any non-HTTP inbound adapter (CLI, worker, admin console, seed command) to identity; before adding a use case to a new bounded context; or when revisiting ADR 2.4.0003 Alternative C
keywords: [adr, identity, authorization, application, fail-closed, defense-in-depth, second-driver, platform-admin, escalation, transversal, issue-115]
status: accepted
created_at: 2026-11-09
updated_at: 2026-12-29
adr_id: "0.0.0020"
decision: 'Identity adopts the ADR 3.7.0001 shape for the four use cases that act on behalf of an authenticated actor (ProvisionRestaurant, CreateUnit, CreateUser, InviteUser): the actor travels in the command, and the use case declares its own access requirement and runs it through AuthorizeActionUseCase before any other statement, while the HTTP boundary keeps authorizing as defense in depth. The ten other identity use cases are out by kind (credential-as-authority, the decision itself, facade-only) and the inventory says why. Implementation is Stage 2.7-identity-application-authorization. With a third bounded context following it, the rule "every use case that acts for an actor authorizes its own target" is transversal (ADR 4.3.0002 §5 trigger): each bounded context keeps its own port shape.'
context_stage: 0.0-global
bounded_context: transversal
---

# ADR 0.0.0020 — Identity use cases that act for an actor authorize their own target

> ⚠️ **Errata (2026-11-09):** §Inventory — `IdentityFacade.provision_account` never accepted `platform_admin`: it takes `tenant_id: str`, and `User` refuses a `platform_admin` with a tenant. Only `ProvisionAccountUseCase` accepts it. What the facade did accept was `owner`, `manager` or `hr` in any existing tenant, which Stage 2.7 closed. No decision content changes — ver a nota no fim deste ADR e o [ADR 2.7.0001](./2_7_0001-identity-authorizes-through-a-narrow-port.md) §Context 4

> ADRs are written and consumed in **English**, even when the rest of the project docs are in Portuguese.

## Status

`accepted` — decided in issue #115 (finding F2 of issue #67). Standalone issue, hence the `0.0`
prefix and `bounded_context: transversal` (CONVENTIONS §1, "ADR global"; the
`check_adr_bounded_context` gate requires `transversal` for a `0_0_*` ADR), as for ADRs 0.0.0014
and 0.0.0018, which also decided identity questions in standalone issues. The content is in fact
transversal: §Decision 5 is the promotion that ADR 4.3.0002 §Decision 5 scheduled for the third
bounded context. The number was checked free on `develop`, on every remote branch and in every
open worktree on 2026-11-09 (`0.0.0019` is taken by issue #154, PR #157).

The decision is taken now and implemented by Stage `2.7-identity-application-authorization`
(roadmap §Stage 2.7). Until that Stage merges, the code still matches ADR 2.4.0003 §1. Several
texts still call the question open, and Stage 2.7 updates them: the facade module docstring, the
docstrings of two identity use cases and two staff modules, the domain doc
`tenancy-and-access.md`, and ADR 3.5.0001 (§Implementation notes).

**Will partially supersede, when Stage 2.7 merges** (each gets an append-only dated note in
that Stage, CONVENTIONS §5):

- ADR 2.4.0003 §Alternative C, the rejection *"duplicates the authorization decision"* (§Decision 3
  below answers it), and the negative consequence about the second inbound adapter.
- ADR 0.0.0014 §Decision 4 › "takes no actor, like every identity use case". The four use cases
  of the inventory take an actor, and the boundary keeps authorizing.
- ADR 0.0.0018 §Decision 3, where the owner route *"reuses"* `InviteUserUseCase`: the owner
  invitation gets its own entry point (§Inventory).
- The check order that ADR 0.0.0018 §Decision 2 and ADR 0.0.0014 §Decision 1 set for
  `ProvisionRestaurantUseCase`, and that concept 2.2 §5.7 sets for user creation (global e-mail
  uniqueness first). That order still holds, but **after** the authorization block. This is the
  same partial supersession ADR 3.7.0001 applied to ADR 3.6.0004.

## Context

1. **Where identity authorizes today.** In the identity HTTP router, every authenticated route
   calls the guard and then the use case. The use cases take no actor (ADR 2.4.0003 §1). Staff
   (ADR 3.7.0001) and scheduling (ADR 4.3.0002) authorize inside each use case.
2. **What a second driver gets today.** It gets more than the issue states. The issue notes that
   the provisioning role is the literal owner role. But `CreateUserUseCase` and
   `InviteUserUseCase` take the role from the command and accept `Role.PLATFORM_ADMIN` with no
   tenant (`create_user.py` › `CreateUserUseCase.execute`, `invite_user.py` ›
   `InviteUserUseCase.execute`). The HTTP guarantee that no route emits a
   platform administrator (ADR 2.4.0003 §2b) comes from the requirement set the router adds in
   `dependencies.py` › `required_permissions_for_role`, because no role holds both
   `manage_users` and `manage_platform`. That set is not part of the use case. A CLI, worker or
   console that calls either use case directly can create a platform administrator, or create an
   owner in any tenant. ADR 2.4.0003 had already flagged this: *"it must be revisited the moment a
   second one appears"* (§Consequences).
3. **When a second driver may appear.** There is no non-HTTP identity driver today. Two are
   foreseeable. The first is an idempotent seed command for the first platform administrator
   (ADR 2.4.0003 §Consequences, with Stage 6.3 as the candidate). The second is any admin console
   or worker that comes with the pilot. The issue asks for the decision before either one exists.
4. **Precedent and its price.** ADR 4.3.0002 §Alternative B rejected retrofitting scheduling
   later because the staff retrofit had cost *"17 use cases and ~20 suites in 3.7"*. Identity's
   affected set is four use cases (inventory below).
5. **What ADR 2.4.0003 §Alternative C objected to.** Its argument was that *"Two places would
   then evaluate access."* The 3.7 shape does not create a second evaluator. The use case
   **declares** a requirement and calls the same `AuthorizeActionUseCase`, which remains the only
   place that **decides**.

## Decision

```
[decision:C] 0.0.0020-1 — does identity authorize its own target in the application layer?
Escolha: yes, ADR 3.7.0001 shape · Alternativas: boundary only (status quo); boundary only + gate
that forbids a non-HTTP identity adapter until a Stage decides; authorizing decorator · Degrau (C): 2
Base: ADR 2.4.0003 §Consequences › "it must be revisited the moment a second one appears";
ADR 3.7.0001 §Alternative A › "the guarantee must hold for whoever constructs the use case";
create_user.py › CreateUserUseCase.execute (accepts Role.PLATFORM_ADMIN with no tenant)
Verificado: sustenta (evidence-verifier, 2026-11-09, 6/6 items); completeness by decision-reviewer
Configuração candidata: nenhuma · Reversível: sim (pre-release; commands and constructors are internal)
```

Rung 2 decides. The fork concerns authentication, tenant isolation and the creation of the most
privileged role, and the option that denies by default is the one where the use case refuses
without help from the caller. Rung 1 points the same way: two bounded contexts already follow the
rule.

```
[decision] P delegado — adotar agora, com Stage própria no roadmap (2.7) e sem esperar o segundo
driver, motivo: critério do sponsor (esqueleto escalável com implementação mínima, não o atalho
que exige refazer a forma depois); o conjunto afetado é de quatro use cases, o custo da dupla
autorização cai em rotas administrativas de baixa frequência, e esperar o driver faria o retrofit
competir com a Stage que o cria.
```

1. **The affected set is every identity use case that acts on behalf of an authenticated actor.**
   Today that is four: `ProvisionRestaurantUseCase`, `CreateUnitUseCase`, `CreateUserUseCase` and
   `InviteUserUseCase`. The inventory below records why each of the other ten is out. "Every" is
   enforced by a property over the `use_cases/` folder (as in staff). An exclusion is a named entry
   with its reason, not something left out by omission.
2. **The actor travels in the command.** The use case keeps its `execute(<Command>) -> <Result>`
   shape (LAYOUT §5, ADR 0.0.0006, ADR 3.7.0001 §Decision 2). The command does not carry the HTTP
   type `AuthenticatedActor`, because the application layer cannot import an inbound adapter. Stage
   2.7's concept picks the application-side type.
3. **The use case declares its requirement, and `AuthorizeActionUseCase` decides it.** Each
   affected use case authorizes its own target before any other statement of `execute`, with the
   permission set it requires. For user creation, that set is "you cannot grant what you do not
   hold" (ADR 2.4.0003 §2), so `required_permissions_for_role` moves from the HTTP adapter to the
   application layer, as ADR 3.7.0001 §Decision 5 moved staff's permission vocabulary into its
   port module. No role table is added, and no access rule is evaluated outside
   `AuthorizeActionUseCase` and the `User` entity (ADR 2.2.0002).
4. **The HTTP boundary keeps authorizing.** Its calls, their order and its status bands do not
   change: the boundary becomes defense in depth, not the only line (ADR 3.7.0001 §Decision 6). The
   e2e suites must pass unchanged.
5. **The rule is transversal from now on.** ADR 4.3.0002 §Decision 5 said that *"it becomes a
   transversal ADR when a third BC repeats it"*. Identity is that third bounded context. The rule:
   **every use case that acts on behalf of an authenticated actor authorizes, before any other
   statement, the target its command declares, and the HTTP boundary keeps its own check.** A new
   bounded context follows it from its first use case. Each bounded context keeps its own port
   shape (ADR 4.3.0002 §Alternative A: no shared port, because `bc-independence` forbids it and the
   shapes differ). For identity, the decision is its own use case. Whether the four use cases
   depend on `AuthorizeActionUseCase` directly or on a narrow port of their own is left to the
   Stage 2.7 concept. LAYOUT §5 has the use case depend on an interface, and a port also gives the
   "denying decision means no effect" property a fake to deny with. A direct dependency has to
   justify the deviation in the concept.
   **Exclusions are named, never implicit.** A use case may stay outside the rule only through an
   entry, with its reason, in its bounded context's inventory, as the table below does for
   identity and ADR 3.7.0001 §Alternative D did for staff (none survived). A use case driven by a
   system job, with no authenticated actor (for example the timeclock sync planned for Stage 7.3),
   is not exempt by default. It waits for the system or delegated actor of issue #75, or for an
   exclusion recorded in its own Stage.

### Inventory — identity use cases on develop at 883ccb8

| Use case | Driver today | Boundary requirement | Status |
|---|---|---|---|
| `ProvisionRestaurantUseCase` | `POST /restaurants` | `manage_platform`, no tenant | **affected** |
| `CreateUnitUseCase` | `POST /restaurants/{id}/units` | `manage_tenant` on the path tenant | **affected** |
| `CreateUserUseCase` | `POST /users` | `{manage_users} ∪ role.permissions`, per requested unit, actor's tenant | **affected** |
| `InviteUserUseCase` | `POST /users/invitations` **and** `POST /restaurants/{id}/owners` | two different requirements (see below) | **affected** |
| `AuthenticateUserUseCase` | `POST /auth/login` | public | out: the password is the authority, no actor exists yet |
| `RefreshSessionUseCase` | `POST /auth/refresh` | public | out: possession of the refresh token is the authority |
| `RevokeSessionUseCase` | `POST /auth/logout` | public | out: same as refresh |
| `RequestPasswordResetUseCase` | `POST /auth/password-reset-requests` | public | out: public by design, constant answer |
| `SetPasswordWithTokenUseCase` | `POST /auth/password` | public | out: the setup token is the authority |
| `AuthorizeActionUseCase` | the guards | — | out: it **is** the decision |
| `ProvisionAccountUseCase` | `IdentityFacade` only | — | out: facade-only; the consumer authorizes (ADR 3.5.0001 §Decision 1; staff's use case authorizes `manage_staff` and `manage_users` before it crosses, ADR 3.7.0001) |
| `SendInvitationUseCase` | `IdentityFacade` only | — | out: facade-only, same reason |
| `RevokeAllSessionsUseCase` | `IdentityFacade` only | — | out: facade-only, same reason |
| `GetAccountRoleUseCase` | `IdentityFacade` only | — | out: facade-only, same reason |

`_invitation.py` is a helper module, not a use case. The four facade-only use cases are out
because ADR 3.5.0001 says the facade does not authorize: its consumer does. Making them authorize
would mean carrying identity's actor across the facade, which reverses ADR 3.5.0001 §Decision 1.
**This exclusion leaves a known residual.** `ProvisionAccountUseCase`, and
`IdentityFacade.provision_account` above it, take the role as input (a string at the facade) and
accept `platform_admin` with no tenant, just as `CreateUserUseCase` does today. Only the staff
gateway's fixed `"employee"` and staff's own authorization protect them. ADR 3.5.0001 already
calls this protection *"a discipline, not a gate"*. Stage 2.7's concept must close or restate it.
The cheapest closure that keeps the facade unauthorized is to restrict the roles the facade accepts
(the facade serves employee logins). A new consumer of any facade-only use case has to be
classified against this table.

**`InviteUserUseCase` carries two requirements.** The tenant route requires the composition set
with the actor's tenant. The platform route requires `manage_platform`, with the literal owner
role and the tenant taken from the path (ADR 0.0.0018 §Decision 3). A single use case that declares
its own requirement cannot choose between the two without reading the actor's role, which is the
access rule leaking out of `AuthorizeActionUseCase`. Stage 2.7 must give the platform owner
invitation its own entry point. A separate use case and a separate command are both acceptable. The
concept picks one, and the owner role stays a code literal.

## Alternatives considered

### Alternative A — Keep authorization at the boundary only (status quo)
- **Pros:** no work; one authorization per request.
- **Cons:** the defect in Context 2 stays reachable as soon as a non-HTTP driver exists, and the
  only reminder is a paragraph in ADR 2.4.0003. The project would also have two conventions, one
  for staff and scheduling and one for identity, which is the split ADR 0.0.0014 §Decision 4 left
  for this issue.
- **Why rejected:** rung 2. Fail-closed depends on a caller's discipline.

### Alternative B — Boundary only, plus a gate that forbids a non-HTTP identity adapter
- **Description:** a test asserts that `features/identity/adapters/inbound/` holds only `http/`,
  so the Stage that adds a driver is forced to reopen the question.
- **Pros:** costs one test now and defers the work until there is a real consumer.
- **Cons:** it closes only the door the gate looks at. A seed script under `scripts/` or a worker
  wired in the composition root calls the use case without being an inbound adapter of identity.
  The retrofit would also land inside the Stage that introduces the driver, which is the
  "redo the shape later" outcome the sponsor's criterion rejects.
- **Why rejected:** this is the shortcut that requires redoing the shape later. Recorded as the
  fallback if Stage 2.7 is ever dropped.

### Alternative C — An authorizing decorator around the four use cases
- **Why rejected:** for the reason in ADR 3.7.0001 §Alternative A. The unguarded use case still
  exists and can be constructed, so the guarantee belongs to the wiring and not to the use case.

### Alternative D — Put all fourteen use cases in scope
- **Why rejected:** five of them have no actor by definition (the credential is the authority),
  one of them is the decision, and four are facade operations whose caller already authorizes. An
  actor field in a login command would be a field nobody can fill.

## Consequences

### Positive
- No direct caller of the four use cases can create a `platform_admin`, an `owner` outside its
  tenant, or a unit in another tenant, because the composition rule of ADR 2.4.0003 §2 is enforced
  wherever the use case is constructed. This holds for those four use cases only, not for account
  creation in identity as a whole: the facade path is the residual named in §Inventory.
- Every bounded context follows the same rule, and a new one starts with it.

### Negative
- **Double authorization on four routes.** Each provisioning and unit route adds one
  `AuthorizeActionUseCase` call: one `users.find_by_id`, plus the unit reads when a unit is named.
  User creation and invitation add `|{manage_users} ∪ role.permissions| × max(1, |units|)` calls,
  which is 1 for an employee, 3 for a manager or hr, and 4 for an owner, per unit. All of these are
  keyed reads on administrative writes, which are expected to be infrequent. That frequency is an
  expectation, not a measurement. Login, refresh, logout and reset take no actor and pay nothing.
  Under load, nothing has been measured. Issue #78 measures staff's double authorization, and the
  same measurement would cover these four routes.
- Mechanical churn: the four commands, their call sites and their unit suites change, and the
  owner invitation gets its own entry point.
- **The guarantee is "authorized", not "authentic".** This is the threat model of ADR 3.7.0001:
  an in-process driver that forges an actor still passes. Issue #75 (actor authenticity, including
  a system or delegated actor that identity issues) and issue #76 (identifier validation outside
  HTTP) were written for staff. Identity has the same two gaps. Widening both issues to identity
  was still pending on 2026-11-09 (a finding recorded on issue #115). Both stay non-goals of
  Stage 2.7.
- **A seed command for the first `platform_admin`** has no actor that can authorize it, by
  definition, since it is the root of trust (ADR 2.4.0003 §2). It needs its own path outside these
  use cases, decided by the Stage that builds it, and it must not reuse `CreateUserUseCase` with a
  bypass.

### Neutral
- Owner self-signup (Step 13) will be a public use case of its own, not
  `ProvisionRestaurantUseCase` with a missing actor: the requirement belongs to the use case.

## Implementation notes (for Stage 2.7)

- Questions for the concept: the application-side actor type; whether the two leak translations
  of `authorize_at_boundary` (ADR 2.4.0001 §5, ADR 0.0.0016) also apply inside the use case or
  stay at the boundary; and the owner invitation's entry point.
- Properties as in staff (`test_use_cases_authorize.py`): a denying decision means no effect;
  totality over `use_cases/` with the named exclusions of the inventory; exact targets; and a
  real-chain test for each role, including a direct call that tries to create a `platform_admin`.
- The append-only notes listed under §Status go in that Stage, along with the texts that still
  call the question open. Those are: the facade module docstring;
  `get_account_role.py` and `provision_restaurant.py` (docstrings);
  `staff/application/ports/out/identity_gateway.py` and
  `staff/adapters/out/identity/local_identity_gateway.py` (docstrings);
  `docs/domain/identity/tenancy-and-access.md`; and ADR 3.5.0001 (append-only note).

## References

- Issue #115; issue #67 (finding F2); issues #75, #76, #78
- [ADR 2.4.0003](./2_4_0003-authorization-composition-at-boundary.md) §1, §2, §2b, §Alternative C, §Consequences
- [ADR 3.7.0001](./3_7_0001-every-staff-use-case-authorizes-its-own-target.md) §Decision 2–6, §Alternative A, threat model
- [ADR 4.3.0002](./4_3_0002-every-scheduling-use-case-authorizes-its-own-target.md) §Decision 5, §Alternatives A and B
- [ADR 0.0.0014](./0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md) §Decision 4
- [ADR 0.0.0018](./0_0_0018-restaurant-owner-is-provisioned-by-invitation.md) §Decision 3
- [ADR 3.5.0001](./3_5_0001-cross-bc-facade-and-gateway-edge.md) §Decision 1
- [ADR 2.2.0002](./2_2_0002-authorization-two-axes-fail-closed.md), [ADR 0.0.0006](./0_0_0006-primary-ports-are-the-use-case-classes.md), [ADR 0.0.0016](./0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
- `src/restaurant_hub/features/identity/adapters/inbound/http/router.py`,
  `src/restaurant_hub/features/identity/adapters/inbound/http/dependencies.py` › `required_permissions_for_role`,
  `src/restaurant_hub/features/identity/application/use_cases/`

## Nota — implementado pela Stage 2.7, com uma correção de §Inventory

**2026-11-09 — [ADR 2.7.0001](./2_7_0001-identity-authorizes-through-a-narrow-port.md) (Stage 2.7, issue #184).** A decisão está implementada. Os pontos que
este ADR deixou para o concept foram fechados lá: o ator é `actor_id: UserId`; os use cases
dependem de um port estreito (`ActionAuthorizer`) que `AuthorizeActionUseCase` cumpre; as duas
traduções de `authorize_at_boundary` valem dentro do use case, pela mesma função que a borda
usa; e o convite de dono tem use case próprio, `InviteOwnerUseCase`. O inventário passou a ter
quinze use cases, cinco afetados e as mesmas dez exclusões.

**Correção de §Inventory.** O parágrafo do resíduo diz que `IdentityFacade.provision_account`
aceita `platform_admin` sem tenant. A fachada nunca aceitou: ela recebe `tenant_id: str` e o
converte para `RestaurantId`, e o `User` recusa `platform_admin` com tenant
(`PlatformAdminTenantError`). Só o use case aceita. O que a fachada aceitava era `owner`,
`manager` ou `hr` em qualquer tenant existente, e a Stage 2.7 fechou isso: a fachada só provisiona
`employee`. No `ProvisionAccountUseCase` o resíduo continua. Um teste garante que só a fachada e o
composition root importam os use cases facade-only, e o primeiro chamador novo reabre a questão.
Nota *append-only*; o corpo acima não foi editado.

## Nota — §Inventory: o resíduo de `ProvisionAccountUseCase` fechado

**2026-11-22 — issue [#211](https://github.com/MarceloSanC/restaurant-hub/issues/211).** O
`ProvisionAccountUseCase` continua fora da regra deste ADR. Ele não age por um ator, só a fachada o
chama, e o consumidor autoriza. Mas a linha dele em §Inventory ganha um complemento: **o papel é
restringido no próprio use case**. `PROVISIONABLE_ROLES` (hoje `{employee}`) é checado como
primeira instrução de `ProvisionAccountUseCase.execute`, antes de qualquer porta, e um papel fora
dele sobe `RoleNotProvisionableError`, a mesma recusa da fachada (ADR 2.7.0001 §Decision 5). Com
isso, o parágrafo *"This exclusion leaves a known residual"* de §Inventory e a frase *"No
`ProvisionAccountUseCase` o resíduo continua"* da nota de 2026-11-09 descrevem um estado que já
não existe. O resíduo fechou no use case, e já não depende de quem o alcança. A varredura de alcance
(CA14) continua valendo para os quatro use cases facade-only, que não autorizam. Detalhes e decisão:
a nota de 2026-11-22 do [ADR 2.7.0001](./2_7_0001-identity-authorizes-through-a-narrow-port.md).
Nota *append-only*; o corpo acima não foi editado.

## Nota — `GetUnitTimezoneUseCase` entra no inventário como facade-only

**2026-11-23 — issue #198 (ADR 4.1.0005).** Um use case novo de identity, classificado contra
§Inventory como o parágrafo do resíduo pede: `GetUnitTimezoneUseCase`, a leitura do fuso da
unidade, tem como único chamador a `IdentityUnitFacade` (terceira classe de
`identity/application/facade.py`). Fica **fora**, facade-only, pela mesma razão das quatro
anteriores: a fachada não autoriza, quem a chama responde pela autorização do seu lado
(ADR 3.5.0001 §Decision 1). É só leitura e endereçado pelo par (tenant, unidade), então não
cria conta nem atravessa tenants. O inventário passa a dezesseis use cases, cinco afetados e
onze exclusões; a exclusão nomeada e o alcance (só a fachada e o composition root podem importá-lo)
estão em `test_use_cases_authorize.py`. Nota *append-only*; o corpo acima não foi editado.

## Nota — `GetMyAccountUseCase` entra no inventário como exclusão de outra espécie

**2026-12-02 — issue #258 ([ADR 0.0.0026](./0_0_0026-a-login-reads-its-own-account-and-units-at-get-me.md)).**
Um use case novo de identity, classificado contra §Inventory: `GetMyAccountUseCase`, a leitura da
própria conta (restaurante e unidades que ela enxerga), dirigido pela rota `GET /me`. Ele **age por
um ator autenticado** e mesmo assim fica **fora**, por exclusão nomeada de uma espécie que a tabela
não tinha: o token verificado é a autoridade e o único alvo é o próprio ator, então o command
(sujeito e tenant do token) não declara alvo a autorizar, e uma permissão que todo papel detivesse
não decidiria nada. Não é facade-only — a fachada não o expõe —, mas o **alcance é vigiado** do mesmo
jeito, porque o use case confia em quem monta o command: só o router de identity e o composition
root podem nomeá-lo (`test_use_cases_authorize.py`, com controle plantado). Um segundo driver entra
por decisão, com autorização própria. O use case continua fail-closed nos fatos do token: sujeito
sumido é 401 e tenant do token diferente do gravado é 403. O inventário passa a dezoito use cases
na pasta, cinco afetados e treze exclusões nomeadas. Nota *append-only*; o corpo acima não foi
editado.

## Nota — dois use cases de plataforma entram como afetados

**2026-12-12 — issue #282 ([ADR 0.0.0029](./0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).**
`StartImpersonationUseCase` e `ListPlatformRestaurantsUseCase` agem por um ator e **autorizam o
próprio alvo** como primeira instrução (`manage_platform`, `tenant_id=None`): entram em `CENARIOS`,
não nas exclusões. Os commands que autorizam passam a levar `acting_tenant_id`, repassado a
`authorize_requirement`; a forma de R3 em `test_use_cases_authorize.py` o confere. O inventário passa
a vinte use cases na pasta, sete afetados e treze exclusões nomeadas. Nota *append-only*; o corpo
acima não foi editado.

## Nota — `ChangeUnitTimezoneUseCase` entra como afetado

**2026-12-27 — issue #236.** `ChangeUnitTimezoneUseCase`, a alteração do fuso de uma unidade já
criada, dirigido por `PATCH /restaurants/{restaurant_id}/units/{unit_id}`, age por um ator e
**autoriza o próprio alvo** como primeira instrução: `manage_tenant` no restaurante do command,
com a unidade do command no pedido (`unit_ids=(command.unit_id,)`), para que o par
(restaurante, unidade) passe pela coerência do passo 5 e a unidade alheia ou inexistente caia na
faixa 403 de corpo constante. Entra em `CENARIOS`, `_MATRIZ_R3` e `_FORMA_R3` de
`test_use_cases_authorize.py`. O inventário passa a vinte e um use cases na pasta, oito afetados e
treze exclusões nomeadas. Nota *append-only*; o corpo acima não foi editado.

## Nota — `GetLoginEmailsUseCase` entra no inventário como facade-only

**2026-12-27 — issue #322 ([ADR 4.6.0001](./4_6_0001-publication-emails-the-affected-staff-after-commit-when-the-restaurant-opts-in.md) §4).**
Um use case novo de identity, classificado contra §Inventory: `GetLoginEmailsUseCase`, a leitura
do e-mail de login de um lote de contas, tem como único chamador `IdentityFacade.login_emails`,
consumida pelo diretório de e-mails de login de scheduling (o aviso de publicação da escala, Stage
4.6). Fica **fora**, facade-only, pela mesma razão das anteriores: a fachada não autoriza, e quem a
chama responde pela autorização do seu lado (`PublishScheduleUseCase` autoriza a publicação antes
de avisar). É só leitura e endereçado pelo tenant: conta de outro restaurante, ou sem restaurante,
é omitida como a desconhecida. O inventário passa a vinte e dois use cases na pasta, oito afetados
e catorze exclusões nomeadas; a exclusão e o alcance estão em `test_use_cases_authorize.py` e no
contrato `identity-facade-only-reach` do `.importlinter`. Nota *append-only*; o corpo acima não foi
editado.

## Nota — `ListUsersUseCase` e `UpdateUserAccessUseCase` entram como afetados

**2026-12-28 — issue #328 ([ADR 0.0.0035](./0_0_0035-listing-accounts-and-editing-role-and-units.md)).**
Listar as contas do restaurante (`GET /users`) e editar papel e unidades de uma
(`PATCH /users/{user_id}`) agem por um ator e **autorizam o próprio alvo** como primeira instrução,
com `view_users` no restaurante do command. Na edição, essa primeira instrução é a parte do requisito
que não depende da conta alvo: o resto (criar a conta como está e como ficaria) só se conhece depois
de lê-la, e é pedido ao mesmo autorizador dentro da unidade de trabalho, antes de qualquer escrita.
Os dois entram em `CENARIOS`, `_MATRIZ_R3` e `_FORMA_R3` de `test_use_cases_authorize.py`. O
inventário passa a vinte e quatro use cases na pasta, dez afetados e catorze exclusões nomeadas. Nota
*append-only*; o corpo acima não foi editado.

## Nota — `ChangeAccountStatusUseCase` entra como afetado

**2026-12-28 — issue #259 ([ADR 0.0.0036](./0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)).**
Desativar e reativar a conta de alguém (`POST /users/{user_id}/deactivation` e `/reactivation`) age
por um ator e **autoriza o próprio alvo** como primeira instrução, com `view_users` no restaurante do
command. Como em `UpdateUserAccessUseCase`, o resto do requisito (`deactivate_users` nas unidades da
conta) só se conhece depois de lê-la, e é pedido ao mesmo autorizador dentro da unidade de trabalho,
antes de qualquer escrita. Entra em `CENARIOS`, `_MATRIZ_R3` e `_FORMA_R3` de
`test_use_cases_authorize.py`. O inventário passa a vinte e cinco use cases na pasta, onze afetados e
catorze exclusões nomeadas. Nota *append-only*; o corpo acima não foi editado.

## Nota — `ReadRestaurantDirectoryUseCase` entra no inventário como facade-only

**2026-12-28 — Stage 13.2 ([ADR 13.2.0001](./13_2_0001-billing-http-access-and-restaurant-directory.md)).**
A leitura de nome e número de unidades dos restaurantes, atrás de `IdentityRestaurantFacade`, para
billing cobrar por unidade. Fica **fora**, facade-only, pela mesma razão das anteriores: quem chama a
fachada responde pela autorização do seu lado, e os três use cases de billing autorizam antes de
ler. É a primeira leitura da fachada que devolve mais de um restaurante; o consumidor só a pede
inteira depois de autorizar `manage_platform`. O inventário passa a vinte e seis use cases na pasta,
onze afetados e quinze exclusões nomeadas. Nota *append-only*; o corpo acima não foi editado.

## Nota — `GetModuleSettingsUseCase` e `UpdateModuleSettingsUseCase` entram como afetados

**2026-12-28 — issue #358 ([ADR 13.6.0001](./13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md)).**
Ler (`GET /module-settings`) e trocar (`PUT /module-settings`) os módulos ligados do restaurante agem
por um ator e **autorizam o próprio alvo** como primeira instrução, com `view_module_settings` e
`manage_tenant` no restaurante do command. Os dois entram em `CENARIOS`, `_MATRIZ_R3` e `_FORMA_R3`
de `test_use_cases_authorize.py`. O inventário passa a vinte e sete use cases na pasta, treze
afetados e catorze exclusões nomeadas. Nota *append-only*; o corpo acima não foi editado.

## Nota — `IssueSystemActorUseCase` entra no inventário como facade-only

**2026-12-28 — issue #75 ([ADR 0.0.0037](./0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md)).**
Emite o ator de sistema que a §Decision 5 esperava. Não autoriza porque não há ator antes dele: a
autoridade é a de quem opera o processo. Só a fachada o chama, e ele entra em `_EXCLUSOES` e
`_FACADE_ONLY` de `test_use_cases_authorize.py` e no contrato `identity-facade-only-reach`. O inventário
passa a vinte e oito use cases na pasta, treze afetados e quinze exclusões nomeadas. O resíduo de
§Consequences para os use cases **de identity** continua: eles recebem `actor_id`, não um ator. Nota
*append-only*; o corpo acima não foi editado.

## Nota — o cadastro público entra como exclusão nomeada

**2026-12-28 — Stage 13.5 ([ADR 13.5.0001](./13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md) §8).**
`CheckEmailRegisteredUseCase` e `OpenRestaurantUseCase` ficam **fora**, facade-only, atrás de
`IdentitySignupFacade`. Diferente das anteriores, quem chama a fachada **também não autoriza**: não
há ator, e a autoridade é o link que chegou à caixa do dono. Por isso `OpenRestaurantUseCase` fixa o
papel e só cria restaurante novo. O inventário passa a trinta use cases na pasta, treze afetados
e dezessete exclusões nomeadas. Em billing, `RequestSignupUseCase` e `ConfirmSignupUseCase` são
exclusões pelo mesmo motivo, na varredura do próprio módulo. Nota *append-only*; o corpo acima não
foi editado.

## Nota — `ReadModuleSettingsUseCase` entra como facade-only, e os três use cases do cliente em ordering

**2026-12-28 — Stage 11.4, issue #385 ([ADR 11.4.0001](./11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)).**
`ReadModuleSettingsUseCase`, atrás de `IdentityModuleFacade`, diz a ordering se o módulo está ligado.
Fica **fora**, facade-only: o restaurante vem da mesa gravada, e quem pergunta não tem ator. O
inventário passa a trinta e um use cases na pasta, treze afetados e dezoito exclusões nomeadas.

Em ordering, `GetCustomerMenuUseCase`, `GetCustomerOrdersUseCase` e `PlaceCustomerOrderUseCase` não têm
ator para autorizar. A primeira instrução deles é `TableAccess.admit`, que resolve o código da mesa, e
`test_use_cases_authorize.py` de ordering os lista pelo nome. Nota *append-only*; o corpo acima não foi
editado.

## Nota — `ReadUnitAudienceUseCase` entra no inventário como facade-only

**2026-12-28 — Stage 9.7 ([ADR 9.7.0001](./9_7_0001-reorder-alert-is-derived-from-the-ledger-entry-and-sent-after-commit.md)).**
A leitura de quais contas, entre as pedidas, ainda têm uma permissão numa unidade, com o e-mail de
cada uma, atrás de `IdentityAudienceFacade`, para inventory avisar do ponto de reposição. Fica
**fora**, facade-only, pela mesma razão das anteriores; e nesta leitura nem há ator: quem a pede é o
livro de estoque, depois do commit, com as contas que ligaram o aviso. O inventário passa a trinta e
dois use cases na pasta, treze afetados e dezenove exclusões nomeadas.
Nota *append-only*; o corpo acima não foi editado.

## Nota — os dois use cases do entregador em delivery

**2026-12-29 — Stage 12.4, issue #407 ([ADR 12.4.0001](./12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md)).**
`GetCourierRunUseCase` e `RecordCourierOutcomeUseCase` não têm ator para autorizar. A primeira instrução
deles é `CourierAccess.admit`, que resolve o link da saída, e `test_use_cases_authorize.py` de delivery os
lista pelo nome. O inventário de identity não muda. Nota *append-only*; o corpo acima não foi editado.

## Nota — `ListDueTillUnitsUseCase`, em ordering, entra como exclusão nomeada

**2026-12-29 — Stage 11.5, issue #414 ([ADR 11.5.0001](./11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md) §8).**
O comando `send-table-orders` precisa saber quais unidades têm pedido por enviar antes de pedir o ator de cada
restaurante. O use case fica **fora** pela mesma razão de `ListLinkedUnitsUseCase` (ADR 10.4.0001 §2): atravessa os
restaurantes, devolve só endereços e não tem rota. Ler e enviar os pedidos de cada unidade é autorizado.
`test_use_cases_authorize.py` de ordering o lista pelo nome. Nota *append-only*; o corpo acima não foi editado.

## Nota — a disponibilidade do cadastro não tem ator

**2026-12-29 — issue #425 ([ADR 0.0.0038](./0_0_0038-login-attempts-are-limited-per-origin-and-new-passwords-have-a-minimum-length.md)).**
Em billing, `GetSignupAvailabilityUseCase` é exclusão nomeada: a tela de quem ainda não tem conta
pergunta, e a resposta é só a configuração do servidor. O inventário de identity não muda. Nota
*append-only*; o corpo acima não foi editado.

## Nota — `ChangeMyNameUseCase` entra como exclusão da espécie de `GET /me`

**2026-12-29 — issue #437 ([ADR 0.0.0039](./0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md) §4).**
A troca do próprio nome (`PUT /me/name`) autentica e não autoriza: o alvo é o próprio ator, e o pedido não
tem como nomear outra conta. É a primeira **escrita** dessa espécie, e uma guarda trava o alcance: só a
rota e o `composition_root` a nomeiam. Nota *append-only*; o corpo acima não foi editado.

## Nota — `ReadAccountNamesUseCase` entra no inventário como facade-only

**2026-12-29 — issue #437 ([ADR 0.0.0039](./0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md) §5).**
O nome de quem lançou, atrás de `IdentityAccountNameFacade`, para as leituras de inventory, ordering e pos.
Fica **fora**, facade-only, pela mesma razão das anteriores: o consumidor autoriza a página antes de ler, e
o restaurante faz parte do endereço. Nota *append-only*; o corpo acima não foi editado.

## Nota — `CorrectOwnerEmailUseCase` e `ReissueSetupLinkUseCase` entram como afetados; `ChangeUnitTimezoneUseCase` virou `UpdateUnitUseCase`

**2026-12-29 — issue #451 ([ADR 0.0.0040](./0_0_0040-a-pending-account-is-repaired-in-place.md) §2 e §5; [ADR 0.0.0032](./0_0_0032-the-owner-changes-a-unit-timezone-through-patch.md), nota de mesma data).**
Corrigir o e-mail de um dono pendente exige `manage_platform`. Reemitir o link autoriza `view_users` na
primeira instrução e, lida a conta, o requisito de criá-la com o papel e em cada unidade que ela tem, como
na edição de acesso. O use case do fuso passou a cobrir também o nome da unidade; o requisito não mudou.
Nota *append-only*; o corpo acima não foi editado.

## Nota — quem importa os facade-only passou a ser a montagem de identity

**2026-12-29 — issue #380 ([ADR 0.0.0042](./0_0_0042-each-bounded-context-is-wired-in-its-own-file.md)).**
Onde o corpo e as notas dizem `composition_root`, leia `composition/identity.py`: é o único arquivo da
montagem que importa os use cases facade-only e o de `GET /me`. A montagem dos outros módulos recebe as
fachadas prontas. O alcance ficou menor, e o contrato e o CA14 nomeiam o arquivo novo. Nota *append-only*; o
corpo acima não foi editado.
