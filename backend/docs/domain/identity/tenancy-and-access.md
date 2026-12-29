---
title: Domínio identity/tenancy-and-access — restaurante, acesso e credenciais (teoria canônica)
description: Camada teórica do subdomínio tenancy-and-access do BC identity — fundamentos, língua ubíqua, regras canônicas e invariantes de isolamento de tenant, papéis fixos e permissões, vínculo usuário↔unidade, autorização, provisionamento, sessões, convite e definição de senha, e fronteiras com staff e scheduling. Backfill que consolida o que os ADRs accepted já decidiram (issue #30)
when-use: Consultar antes de escrever o concept.md de qualquer Stage que toque o BC identity (tenancy, papéis, permissões, membership, login, sessão, convite, senha) ou que consuma o acesso de identity a partir de outro BC; é a base que os concepts consomem em vez de re-derivar dos ADRs 2.x
keywords: [domain, identity, tenancy, tenant, restaurante, unidade, usuario, conta, rbac, papel, permissao, membership, vinculo, visibilidade, bypass, tenant-wide, autorizacao, fail-closed, provisionamento, platform-admin, sessao, refresh, rotacao, reuso, logout, fachada-de-acesso, convite, conta-pendente, token-de-setup, definicao-de-senha, redefinicao, enumeracao, unidade-de-trabalho, fachada, lingua-ubiqua]
status: accepted
created_at: 2026-11-02
updated_at: 2026-12-29
bounded_context: identity
subdomain: tenancy-and-access
references:
  - ../staff/workforce.md
  - ../scheduling/shift-scheduling.md
  - ../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md
  - ../../adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md
  - ../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md
  - ../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md
  - ../../adr/0_0_0018-restaurant-owner-is-provisioned-by-invitation.md
  - ../../adr/0_0_0020-identity-use-cases-authorize-their-own-target.md
  - ../../adr/0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md
  - ../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md
  - ../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md
  - ../../adr/0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md
  - ../../adr/0_0_0038-login-attempts-are-limited-per-origin-and-new-passwords-have-a-minimum-length.md
  - ../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md
  - ../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md
  - ../../adr/11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md
  - ../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md
  - ../../adr/12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md
  - ../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md
  - ../../adr/2_1_0001-identity-aggregates-and-membership.md
  - ../../adr/2_1_0002-platform-admin-without-tenant.md
  - ../../adr/2_2_0001-revocable-refresh-session-port.md
  - ../../adr/2_2_0002-authorization-two-axes-fail-closed.md
  - ../../adr/2_2_0003-application-errors-in-identity-hierarchy.md
  - ../../adr/2_2_0004-synchronous-port-signatures.md
  - ../../adr/2_3_0001-integration-tests-require-real-postgres.md
  - ../../adr/2_3_0002-identity-schema-tenant-and-constraints.md
  - ../../adr/2_3_0003-add-is-insertion-not-upsert.md
  - ../../adr/2_3_0004-session-retention-and-purge.md
  - ../../adr/2_3_0005-names-persisted-verbatim.md
  - ../../adr/2_4_0001-http-error-status-mapping.md
  - ../../adr/2_4_0002-decode-extends-token-issuer.md
  - ../../adr/2_4_0003-authorization-composition-at-boundary.md
  - ../../adr/2_4_0004-security-adapter-parameters.md
  - ../../adr/2_5_0001-email-sender-in-shared.md
  - ../../adr/2_5_0002-dedicated-single-use-setup-token.md
  - ../../adr/2_5_0003-password-change-revokes-sessions.md
  - ../../adr/2_5_0004-unusable-hash-for-pending-accounts.md
  - ../../adr/2_6_0001-identity-unit-of-work-port-and-ambient-connection.md
  - ../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md
  - ../../adr/2_7_0001-identity-authorizes-through-a-narrow-port.md
  - ../../adr/3_4_0001-staff-owned-access-guard-port.md
  - ../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md
  - ../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md
  - ../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md
  - ../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md
  - ../../adr/3_5_0003-termination-revokes-sessions-account-remains.md
  - ../../adr/3_7_0001-every-staff-use-case-authorizes-its-own-target.md
  - ../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md
  - ../../adr/3_9_0001-error-roots-by-meaning-status-by-map.md
  - ../../adr/4_1_0004-hr-reads-schedules-in-member-units.md
  - ../../adr/4_1_0005-unit-timezone-owned-by-identity.md
  - ../../adr/4_5_0001-scheduling-permissions-in-the-identity-role-map.md
  - ../../adr/7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md
  - ../../adr/9_1_0002-manage-products-for-owner-and-manager.md
  - ../../adr/9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md
  - ../../adr/10_1_0003-manage-sales-for-owner-and-manager-per-unit.md
  - ../../adr/10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md
  - ../../adr/11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md
  - ../../adr/11_3_0002-price-under-manage-products-and-sold-out-under-operate-menu.md
  - ../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md
  - ../../adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md
  - ../../adr/13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md
  - ../../adr/8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md
---

# Domínio identity/tenancy-and-access — restaurante, acesso e credenciais

> **Camada teórica** ([ADR 0.0.0003](../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md)):
> este doc fixa o *o quê* e o *porquê* do subdomínio — conceitos, regras canônicas, invariantes e
> língua ubíqua. **Não é spec de implementação**: schemas, tabelas, endpoints e edge cases vivem no
> `technical.md` + código de cada Stage. Onde os insumos ratificados não fixam uma regra, o ponto é
> registrado como **lacuna declarada** (§5) — nunca decidido aqui.
>
> **Backfill (issue #30).** O ADR 0.0.0003 previa este doc como a primeira instância de
> `docs/domain/`, o gate de domínio do Step 2. O Step 2 foi executado sem ele (Stages 2.1–2.6
> `done`), e a teoria ficou espalhada no `overview.md`, nos ADRs 2.x e nos concepts das Stages.
> Este doc **consolida** o que já foi ratificado — toda regra abaixo cita a sua fonte, nenhuma é
> nova. O que a consolidação achou de contraditório ou desatualizado nas fontes está em §7, não
> reconciliado em silêncio.

---

## 1. Propósito e escopo

O subdomínio **tenancy-and-access** cobre a teoria de **quem existe** no sistema e **o que cada um
alcança**:

- o **restaurante** como tenant e o **isolamento** entre tenants;
- a **unidade** como filial do restaurante;
- o **usuário** (conta de acesso) e o seu **papel fixo**, com o conjunto de **permissões** que o
  papel concede (eixo A);
- o **vínculo usuário↔unidade** e a **visibilidade** de unidade que ele produz (eixo B);
- a **autorização**: a ordem normativa das checagens, a composição na borda e de onde vem o tenant;
- o **provisionamento**: quem cria restaurante, dono, unidade e usuário;
- as **credenciais**: login, sessão revogável, rotação e reuso de refresh, logout;
- a **conta pendente**: convite, link de definição de senha, redefinição e o que definir a senha
  revoga;
- a **atomicidade** das escritas de identity e as **fronteiras** com staff e scheduling.

É a base que os `concept.md` de qualquer Stage futura de identity consomem — e que staff
([`workforce.md`](../staff/workforce.md) §3.8, §4) e scheduling
([`shift-scheduling.md`](../scheduling/shift-scheduling.md) §3.10.2, §4) leem como insumo.

**Fora do escopo deste subdomínio** (fronteiras negativas ratificadas):

- **Função de trabalho** (cozinheiro, atendente…) — é do BC `staff`, customizável por restaurante.
  **Papel ≠ função** (`overview.md` §9 Glossário; [`workforce.md`](../staff/workforce.md) §2).
- **O registro de funcionário** e o seu ciclo de vida (desligamento, recontratação) — `staff`. Este
  doc fixa só o que identity faz quando staff a aciona (§3.9).
- **Auto-cadastro do dono e cobrança** — Step 13 (`roadmap.md` §"Tabela de Steps").
  O provisionamento v1 é ato de plataforma (§3.5).
- **Escala** — permissões de escala são do BC `scheduling`, que estende o vocabulário de
  permissões de identity ([ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md);
  [`shift-scheduling.md`](../scheduling/shift-scheduling.md) §4).

---

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Restaurante** (tenant) | Cliente da plataforma, isolado dos demais (`overview.md` §9, "Tenant"). O restaurante **é** o tenant: a sua identidade é o `tenant_id` de tudo o que lhe pertence; não existe entidade `Tenant` separada ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision). |
| **Unidade** | Filial de um restaurante. Pertence a exatamente um restaurante, que é o seu tenant ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision). "Unidades não compartilham funcionários (não se enxergam)" (`overview.md` §3). Tem fuso próprio, `Unit.timezone` (§3.9). |
| **Usuário** (conta) | Conta de acesso de uma pessoa: e-mail de login, papel fixo, tenant e nome opcional (§3.5). Distinto do **registro de funcionário** de staff — uma pessoa tem no máximo uma conta e pode ter vários registros ([`workforce.md`](../staff/workforce.md) §3.1). |
| **Papel** (de acesso) | Um de **cinco** valores fixos: `platform_admin`, `owner` (dono), `manager` (gerente), `hr` (RH), `employee` (funcionário) (`overview.md` §3 "RBAC"; concept 2.1 §5 regra 5). Não é customizável. |
| **Permissão** | Capacidade que um papel concede (eixo A). O mapa papel → permissões é fixo e total (concept 2.1 §5 regra 6). "Ver o tenant inteiro" **não** é permissão — é bypass do eixo B (concept 2.1 §7). |
| **Vínculo** (membership) | Ligação mínima usuário↔unidade, sem papel por unidade ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision). É o que dá visibilidade de unidade aos papéis escopados. |
| **Visibilidade** | Quais unidades um usuário enxerga (eixo B). Ortogonal às permissões ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision). |
| **Bypass de unidade** | `owner` e `platform_admin` enxergam todo o seu escopo sem vínculo; `manager`, `hr` e `employee` só as unidades vinculadas (concept 2.1 §5 regra 4). |
| **Permissão tenant-wide** | Permissão cujo alvo é o restaurante, não a unidade; dispensa nomear unidade. Conjunto enumerado: `manage_job_functions`, `manage_schedule_settings`, `view_schedule_settings`, `view_users`, `manage_products` e `view_module_settings` ([ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) §1). |
| **Admin de plataforma** | `platform_admin`: gerencia acessos e tenants (`overview.md` §3), vive **fora de qualquer tenant** ([ADR 2.1.0002](../../adr/2_1_0002-platform-admin-without-tenant.md)). |
| **Provisionar** | Criar o restaurante com o seu primeiro dono (ato de plataforma — [ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md)); por extensão, criar a conta pendente de um funcionário ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §3). |
| **Sessão** | Registro revogável de um login, guardado pela impressão (fingerprint) do refresh token, nunca pelo valor ([ADR 2.2.0001](../../adr/2_2_0001-revocable-refresh-session-port.md) §Decision). |
| **Access token** | Credencial curta e assinada que carrega usuário, papel, tenant e sessão (concept 2.4; `AccessTokenClaims`). Não é revogável antes de expirar ([ADR 2.5.0003](../../adr/2_5_0003-password-change-revokes-sessions.md) §Decision). |
| **Refresh token** | Credencial opaca que renova o par; **rotaciona** a cada uso ([ADR 2.2.0001](../../adr/2_2_0001-revocable-refresh-session-port.md) §Context, "persisted and rotated"; concept 2.4 §5 regra 5). |
| **Reuso** | Reapresentação de um refresh cuja sessão já foi revogada — sinal de roubo; derruba todas as sessões do usuário (concept 2.4 §5 regra 5). |
| **Token de setup** | Token dedicado, de uso único e com propósito (convite ou redefinição), que só serve para **definir a senha** ([ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md)). |
| **Conta pendente** | Conta criada sem senha utilizável (hash inutilizável), que só se torna usável pelo link de definição de senha ([ADR 2.5.0004](../../adr/2_5_0004-unusable-hash-for-pending-accounts.md); [ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §1). |
| **Conta desativada** | Conta que existe e não dá acesso a nada até ser reativada; papel, vínculos e senha ficam guardados (§3.5; [ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)). Não é o mesmo que o registro de funcionário inativo, de staff. |
| **Link entregue em mãos** | O mesmo link de definição de senha do convite, devolvido uma vez ao gestor para entrega física, com prazo próprio ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §2, §3b). Não há senha provisória. |
| **Fachada de identity** | Módulo in-process com tipos primitivos, única porta por onde outro BC alcança identity ([ADR 3.5.0001](../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md) §1, §4). Tem duas classes: as operações de conta e a **fachada de acesso**, que expõe a decisão de autorização ([ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md) §Decision 2). |

> **Linguagem de produto × modelo.** O sponsor descreveu o acesso em três níveis —
> **ouro/prata/bronze**. Isso é linguagem de produto, não o modelo: ouro ≈ `owner`,
> prata ≈ `manager`/`hr` (escopados por atribuição), bronze ≈ `employee`; `platform_admin` fica
> fora dos três. O modelo segue com os cinco papéis (decisões de kickoff de 2026-07-19, registradas
> em [`overview.md`](../../overview.md) §3 "Decisões de kickoff (2026-07)" e citadas em [`workforce.md`](../staff/workforce.md) §4 e
> [`shift-scheduling.md`](../scheduling/shift-scheduling.md) §4 como "kickoff #9/#10").

---

## 3. Conceitos e regras canônicas

### 3.1 Restaurante, unidade e isolamento de tenant

**Regras canônicas:**

- **Três agregados, ligados só por id.** `Restaurant`, `Unit` e `User` são raízes de agregado
  separadas; `Unit.restaurant_id` e `User.tenant_id` são ids, nunca referência de objeto
  ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision).
- **O tenant da unidade é o seu restaurante.** Toda linha de identity (e dos BCs seguintes) que
  pertence a um restaurante carrega o seu id como `tenant_id`; o isolamento é **row-level** num
  único banco na v1 (`roadmap.md` §"Premissas adotadas no Roadmap" › ROADMAP-3).
- **Todo usuário de papel de restaurante tem tenant; só o `platform_admin` não tem.** `tenant_id`
  ausente ⇔ papel `platform_admin` — a exceção explícita e única às regras de isolamento; não
  existe "tenant plataforma" fabricado
  ([ADR 2.1.0002](../../adr/2_1_0002-platform-admin-without-tenant.md) §Decision; concept 2.1 §5
  regras 1–2). Tenant em branco é ausência de tenant, não um tenant
  (`src/restaurant_hub/features/identity/domain/entities/user.py`, `User.__post_init__`).
- **Vínculo só dentro do tenant.** Um usuário só se vincula a unidade do próprio tenant, e o
  `platform_admin` não se vincula a unidade nenhuma (`User.link_to_unit`;
  [ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision). O vínculo
  entre tenants é **irrepresentável**, não só desencorajado: a persistência ancora o vínculo no
  tenant dos dois lados ([ADR 2.3.0002](../../adr/2_3_0002-identity-schema-tenant-and-constraints.md)
  §Decision 1).
- **Nenhum usuário de tenant enxerga unidade de outro tenant**, qualquer que seja o papel
  (concept 2.1 §5 regra 4).
- **A sessão alcança o tenant pelo usuário.** Sessão não carrega tenant próprio; a fonte da verdade
  é o tenant do usuário ([ADR 2.3.0002](../../adr/2_3_0002-identity-schema-tenant-and-constraints.md)
  §Decision 3).
- **Nomes são dados livres, gravados verbatim.** Nome de restaurante e de unidade não pode ser
  vazio (domínio) e é persistido byte a byte, sem normalização nem unicidade
  ([ADR 2.3.0005](../../adr/2_3_0005-names-persisted-verbatim.md) §Decision).

### 3.2 Papéis fixos e permissões (eixo A)

**Regras canônicas:**

- **Conjunto fechado de cinco papéis**; nenhum outro valor é papel (concept 2.1 §5 regra 5;
  `overview.md` §3 "RBAC").
- **O mapa papel → permissões é fixo, total e mora no domínio** — todo papel tem entrada, ainda que
  vazia; `has_permission(p)` ⇔ `p` está no conjunto do papel (concept 2.1 §5 regra 6). A
  totalidade é guardada por teste (`role.py`, docstring do módulo).
- **Acesso de plataforma ≠ acesso de restaurante.** O `platform_admin` detém **só**
  `manage_platform`, e nenhum papel de restaurante detém `manage_platform` (concept 2.1 §5 regra
  7; [ADR 2.1.0002](../../adr/2_1_0002-platform-admin-without-tenant.md) §Decision).
  Desde a issue #282 o admin pode abrir uma **sessão de acesso** separada, que age como `owner` de
  um restaurante escolhido; a sessão própria do admin continua sem permissão de restaurante
  ([ADR 0.0.0029](../../adr/0_0_0029-platform-admin-acts-as-owner-in-a-restaurant.md)).
- **As permissões crescem por BC, por decisão.** O vocabulário nasceu com três capacidades de
  identity e foi estendido por staff com `manage_staff` e `manage_job_functions`
  ([ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md) §Decision);
  scheduling estende com três famílias unit-scoped — ler, gerenciar, própria
  ([ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md) §Decision), ainda não
  presentes no mapa de identity (§5).
- **Quem convida vê quem existe.** `view_users` (issue #328) é a leitura das contas do restaurante:
  dono, gerente e RH, os mesmos que detêm `manage_users`. É tenant-wide, porque a listagem não
  nomeia unidade; o que cada um recebe é a visibilidade de conta de §3.3
  ([ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md) §1–§2).
- **Desativar conta é do dono e do RH.** `deactivate_users` (issue #259) é unit-scoped, e o papel de
  quem a detém ainda limita o alvo (`Role.can_deactivate`): o dono alcança todos os papéis do
  restaurante; o RH, gerente e funcionário. O gerente não a detém e continua criando e editando RH,
  por isenção nomeada ([ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) §2–§3).

**Matriz vigente** (`src/restaurant_hub/features/identity/domain/value_objects/role.py`,
`_ROLE_PERMISSIONS`, em 2026-12-28; as permissões de escala estão no
[ADR 4.5.0001](../../adr/4_5_0001-scheduling-permissions-in-the-identity-role-map.md), e `manage_stock`
e `operate_menu`, nos ADRs 9.2.0002 e 11.3.0002):

| Papel | `manage_platform` | `manage_tenant` | `manage_users` | `deactivate_users` | `view_users` | `manage_staff` | `manage_job_functions` | `manage_products` | `manage_sales` | `manage_pos_connection` |
|---|---|---|---|---|---|---|---|---|---|---|
| `platform_admin` | ✔ | | | | | | | | | |
| `owner` | | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `manager` | | | ✔ | | ✔ | ✔ | ✔ | ✔ | ✔ | |
| `hr` | | | ✔ | ✔ | ✔ | ✔ | ✔ | | | |
| `employee` | | | | | | | | | | |

- **Produtos vendidos são do dono e do gerente.** `manage_products` (Stage 9.1) é ler e editar o
  cadastro do restaurante e, desde a Stage 9.5, a ficha técnica dele; RH e funcionário não têm
  acesso ([ADR 9.1.0002](../../adr/9_1_0002-manage-products-for-owner-and-manager.md);
  [ADR 9.5.0001](../../adr/9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md)).
- **O cardápio da unidade é de quem trabalha nela.** `operate_menu` (Stage 11.3), unit-scoped, é ver
  o cardápio e marcar o que esgotou: dono, gerente, RH e funcionário, cada um nas suas unidades. Preço
  e ordem seguem em `manage_products`
  ([ADR 11.3.0002](../../adr/11_3_0002-price-under-manage-products-and-sold-out-under-operate-menu.md)).
- **Pedido em mesa** (Stage 11.1), por unidade: `operate_ordering`, de abrir mesa a tocar a fila da
  cozinha, é de **todo** papel do restaurante, inclusive `employee`; `manage_tables` é do dono e do
  gerente
  ([ADR 11.1.0002](../../adr/11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md)).
- **Ponto é do dono, do gerente e do RH, por unidade.** `manage_attendance` (Stage 7.4) é ver o
  previsto × realizado e sincronizar o relógio; funcionário e admin da plataforma não têm acesso
  ([ADR 7.4.0002](../../adr/7_4_0002-attendance-permission-and-the-three-read-edges-of-timeclock.md)).
- **A ligação com o PDV é só do dono.** `manage_pos_connection` (Stage 10.3) cobre as chaves do Eyemobile e a
  loja de cada unidade; o gerente só sincroniza a venda das unidades dele, com `manage_sales`
  ([ADR 10.3.0002](../../adr/10_3_0002-the-owner-connects-the-shop-and-the-manager-syncs.md)).
- **O hub é do dono e do gerente, por unidade.** `view_hub` (Stage 8.2) abre os painéis; a Unidade Geral
  são todas as unidades que a pessoa enxerga, cada uma autorizada
  ([ADR 8.2.0001](../../adr/8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md)).

- **`manager` e `hr` coincidem em staff e, em identity, divergem só em desativar conta** (acima). A
  outra divergência é de **família de operação** e mora na escala: o RH mexe no cadastro e **lê** a escala das unidades de que é
  membro; mexer na escala é do gerente e do dono
  ([ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md) §Decision, com
  errata; [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md) §Decision).
- **Os módulos ligados são do restaurante.** Todo papel do restaurante lê (`view_module_settings`,
  Stage 13.6, tenant-wide), porque o menu de cada um depende deles; só o dono muda
  (`manage_tenant`). Desligar um módulo só o tira do menu: não é controle de acesso, e as rotas
  dele seguem respondendo a quem tem a permissão
  ([ADR 13.6.0001](../../adr/13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md)
  §Decision 4–5). A exceção é a rota sem login de pedidos em mesa, que fecha com o módulo
  ([ADR 11.4.0001](../../adr/11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)
  §Decision 4).
- **`employee` tem só autoatendimento e a operação da unidade:** lê a própria escala, a configuração
  dela e os módulos ligados; marca o que esgotou no cardápio e opera o pedido em mesa. Não gerencia
  nada ([ADR 4.5.0001](../../adr/4_5_0001-scheduling-permissions-in-the-identity-role-map.md);
  [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md), com notas).
- **Negar acesso é regra de negócio.** As negações de autorização são erros de **domínio** de
  identity — quem pode fazer o quê é regra de produto
  ([ADR 3.9.0001](../../adr/3_9_0001-error-roots-by-meaning-status-by-map.md) §Decision 3, que
  supera o [ADR 2.2.0003](../../adr/2_2_0003-application-errors-in-identity-hierarchy.md)).

### 3.3 Vínculo usuário↔unidade e visibilidade (eixo B)

**Regras canônicas:**

- **O vínculo é mínimo**: usuário + unidade, sem papel por unidade ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md)
  §Decision); o papel é **único no tenant** (idem, §Context). Papel por
  unidade é evolução prevista que cabe como atributo do vínculo sem refazer a forma (concept 2.1
  §7 "Fronteiras de agregado e esqueleto de membership").
- **Os dois eixos são ortogonais** — o papel diz o que se faz; o vínculo diz onde
  ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) §Decision).
- **Quem enxerga qual unidade** (concept 2.1 §5 regra 4; `User.can_view_unit`):
  - `platform_admin` — qualquer unidade, resolvido antes de qualquer comparação de tenant;
  - usuário de tenant — **nunca** unidade de outro tenant;
  - `owner` — todas as unidades do próprio tenant, sem vínculo;
  - `manager`, `hr`, `employee` — só as unidades para as quais existe **vínculo do próprio
    usuário**: o vínculo de outro usuário do mesmo tenant não concede nada.
- **A visibilidade não confia no filtro do repositório.** O domínio casa usuário **e** unidade no
  vínculo; um repositório que devolvesse vínculo alheio não concederia visibilidade (concept 2.2
  §5 regra 13).
- **Vínculo é relação, não multiconjunto**: unidades repetidas no pedido viram um vínculo só
  (concept 2.2 §5 regra 15).
- **O vínculo nasce com a conta e pode ser editado depois.** `POST /users`, convite e login de
  funcionário fixam os primeiros vínculos; a edição de acesso (§3.5) **substitui a lista inteira**
  ([ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md) §3). Tirar a unidade de uma conta não mexe no registro de
  funcionário ligado a ela.
- **Quem enxerga qual conta** (`User.can_view_account`, [ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md) §2): o dono,
  todas as do restaurante; gerente e RH, a própria e as que têm vínculo com alguma unidade sua;
  conta de outro restaurante, ninguém. A conta visível vem com **todos** os seus vínculos, inclusive
  os de unidade que quem pede não enxerga: escondê-los faria a edição derrubar vínculo sem ninguém
  ver.

### 3.4 Autorização

**Ordem normativa, falha fechada.** Uma única autorização avalia, nesta ordem, e **levanta** uma
exceção distinta na primeira checagem que falha — nunca devolve um booleano que o chamador possa
esquecer de checar ([ADR 2.2.0002](../../adr/2_2_0002-authorization-two-axes-fail-closed.md)
§Decision; concept 2.2 §5 regras 6 e 8):

1. **O ator existe.**
2. **Eixo A** — o papel do ator concede a permissão.
3. **Escopo de tenant** — para quem não é `platform_admin`, o tenant alvo é **obrigatório** e tem de
   ser o do ator. É obrigação, não filtro: omitir o tenant alvo é negado.
4. **Exigência de unidade** — sem unidade alvo, só passa quem bypassa o escopo de unidade **ou**
   exerce uma permissão tenant-wide
   ([ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) §2). Fecha
   a escalada por omissão: um gerente não ganha alcance de tenant por deixar de nomear a unidade.
5. **Eixo B** — com unidade alvo, ela existe, pertence ao tenant alvo quando um tenant alvo foi
   declarado (coerência que vale também para o `platform_admin`) e o ator a enxerga.

A ordem é contrato: um ator que falha em várias checagens recebe o erro da primeira, e há teste que
quebra se ela for reordenada ([ADR 2.2.0002](../../adr/2_2_0002-authorization-two-axes-fail-closed.md)
§Decision). A autorização devolve o ator **e o escopo que acabou de validar**, para que nenhum
chamador re-derive o alvo da requisição (idem).

**A dispensa de unidade é por permissão, nunca por papel.** Entrar no conjunto tenant-wide é ato
deliberado, com teste de lista explícita; `manage_staff` fica fora de propósito — registro de
funcionário mora numa unidade
([ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) §3, §5). A
dispensa retira a *exigência de nomear* a unidade; não retira checagem nenhuma (idem, §4).

**Composição na borda de identity.** O adapter declara quais permissões a ação exige e o escopo
alvo, e delega **toda** decisão à autorização acima — sem tabela de papéis própria, sem bypass
próprio ([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §1).

**Todo use case que age em nome de um ator autoriza o próprio alvo** — regra transversal, válida
em staff, scheduling e identity
([ADR 0.0.0020](../../adr/0_0_0020-identity-use-cases-authorize-their-own-target.md) §Decision 5).
Em identity eram cinco quando a regra entrou (provisionar restaurante, convidar dono pela plataforma,
criar unidade, criar usuário e convidar usuário); o inventário atual, com listar contas e editar
acesso, está nas notas do ADR 0.0.0020. O ator viaja no command, e a primeira instrução de cada um declara
o requisito — o mesmo que a borda declara — à mesma autorização
([ADR 2.7.0001](../../adr/2_7_0001-identity-authorizes-through-a-narrow-port.md) §Decision 3). A
borda continua autorizando antes (defesa em profundidade). Ficam fora, por exclusão **nomeada**: os
use cases cuja autoridade é uma credencial (login, refresh, logout, pedido de redefinição, definição
de senha), a própria decisão de acesso e os quatro que só a fachada chama — esses, quem chama a
fachada autoriza. Um use case novo entra numa das duas listas ou a suíte reprova. **"Não se concede
o que não se detém" vale para quem chama direto os use cases que criam conta ou editam acesso**, não só pela API: nenhum
papel detém ao mesmo tempo `manage_users` e `manage_platform`, então por eles ninguém cria um
`platform_admin`, e um `owner` de outro tenant é negado no passo de tenant. A fachada de
provisionamento, que não autoriza, só aceita o papel `employee` (ADR 2.7.0001 §Decision 5), e o use
case por trás dela recusa sozinho, antes de qualquer leitura, todo papel fora do mesmo conjunto
(issue #211, nota de 2026-11-22 do ADR 2.7.0001): chamado direto, ele também não cria conta
privilegiada.

**A mesma decisão, para quem está fora de identity.** Outro BC não recompõe a autorização: ele a
pede à **fachada de acesso** (`IdentityAccessFacade`, segunda classe de `application/facade.py`),
em primitivos — o principal autenticado, o nome da permissão, o tenant e a unidade alvo **como o
chamador os declarou** — e recebe um `AccessGrant` (papel, tenant do ator, unidade aprovada) ou a
exceção de identity crua ([ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
§Decision 2). As duas traduções que fecham oráculos (ator sumido → credencial inválida; unidade
inexistente → não visível) moram numa cópia só, `authorize_at_boundary`
(`application/use_cases/authorize_action.py`), que o guard HTTP de identity e a fachada de acesso
chamam (idem, §Decision 2). A fachada **não** resolve o tenant omitido — a omissão só tem
significado no contrato de quem chama (idem, §Decision 2); autenticar a requisição continua no
adapter de entrada de identity, que publica o `AccessPrincipal` da fachada (idem, §Decision 3).

**Antes do passo 1, a fachada confere quem chama e o alvo** ([ADR 0.0.0037](../../adr/0_0_0037-only-identity-issues-actors-and-commands-act-as-a-system-actor.md)): ator que identity não emitiu e
identificador vazio, em branco ou com byte NUL são recusados com erro tipado, antes de qualquer
repositório. Vale para todo BC, sem que o tradutor dele repita a regra.

**Ator de sistema.** Comando agendado não tem usuário: age por um ator que identity emite
(`IdentitySystemActorFacade`), preso a **um** restaurante e a **uma** finalidade. Cada finalidade tem o
seu conjunto fixo e mínimo de permissões (`SystemPurpose`), que nunca inclui a plataforma, as contas
nem o restaurante inteiro. Ele passa pelos eixos acima sem bypass nenhum, inclusive o de unidade. Não é
conta nem papel, e a borda HTTP não o emite (idem). Quem o usa são os comandos `sync-sales` e
`sync-timeclock` ([ADR 10.4.0001](../../adr/10_4_0001-scheduled-syncs-reread-the-last-closed-week-and-never-replace-a-file-day.md))
e `send-table-orders` ([ADR 11.5.0001](../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md)).

**"Não se concede o que não se detém" — nas rotas de tenant.** Criar ou convidar um usuário de
papel `P` exige do ator `manage_users` **mais todas as permissões de `P`**, derivado do mapa de
papéis, uma autorização por permissão e **uma por unidade pedida**
([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §2, §3; concept 2.5
§5 regra 12). **Exceções nomeadas:** `manage_schedule` e, desde a Stage 9.2, `manage_stock` se
concedem sem deter (`GRANTABLE_WITHOUT_HOLDING`; decisão do sponsor de 2026-12-02, issue #269, nota do
[ADR 4.5.0001](../../adr/4_5_0001-scheduling-permissions-in-the-identity-role-map.md)) — o RH não
mexe na escala nem no estoque, mas cria quem mexe. Desde a Stage 9.1, `manage_products` também é
isenta, em caráter provisório: a decisão do sponsor não a cobre e a pergunta está aberta
([ADR 9.1.0002](../../adr/9_1_0002-manage-products-for-owner-and-manager.md)).
Desde a Stage 10.1, `manage_sales` (ver o faturamento) também, com a mesma pergunta aberta
([ADR 10.1.0003](../../adr/10_1_0003-manage-sales-for-owner-and-manager-per-unit.md) §2).
Desde a Stage 11.1, `manage_tables` também é isenta
([ADR 11.1.0002](../../adr/11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md) §3).
Desde a Stage 8.2, `view_hub` também ([ADR 8.2.0001](../../adr/8_2_0001-view-hub-per-unit-and-the-general-unit-is-what-the-actor-sees.md) §1).
Desde a Stage 12.2, `manage_deliveries`, por unidade, também é isenta
([ADR 12.2.0001](../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md)).
Daí: o dono cria
qualquer papel de restaurante; gerente e RH
criam gerente, RH e funcionário, mas não dono; ninguém cria `platform_admin` por essa rota. A edição de acesso usa a mesma regra (§3.5). **Não é propriedade
universal do sistema**: vale para essas rotas (ADR 2.4.0003 §2).

**De onde vem o tenant** ([ADR 0.0.0005](../../adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md)
§Decision, cláusulas 1–3, transversal):

- O tenant que decide o acesso **sempre deriva do token**; tenant que chega na requisição é
  declaração conferida contra ele, nunca fonte. As únicas exceções são as três rotas do cliente na mesa
  e as duas do entregador, sem token: o tenant sai da mesa gravada que tem o código (ADR 11.4.0001) ou do
  link gravado da saída ([ADR 12.4.0001](../../adr/12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md)).
- O tenant aparece no caminho da requisição **só** quando o BC é dono do restaurante como recurso
  endereçável (identity é; staff não — os dois BCs que o ADR mede;
  [`shift-scheduling.md`](../scheduling/shift-scheduling.md) §3.10.2 aplica a mesma leitura a scheduling) ou quando o ator age fora do próprio tenant
  (`platform_admin`).
- O tenant do usuário criado **nunca** vem do corpo: nas rotas de tenant é o do ator; na rota de
  plataforma é o restaurante do caminho, resolvido contra o banco
  ([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §4).
- A checagem não é vazia: o tenant do token é comparado com o do usuário **carregado do banco**
  ([ADR 0.0.0005](../../adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md)
  §Decision, último parágrafo).
- Quando a borda de staff omite o tenant alvo, ele é o do ator — resolvido pelo adapter de staff
  que produziu o ator (`LocalAccessGuard`), não pela fachada nem pelo composition root
  ([ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
  §Decision 4, que emenda o *local* da cláusula 3 do ADR 0.0.0005 para staff; o princípio fica).

**Respostas que não viram oráculo** ([ADR 2.4.0001](../../adr/2_4_0001-http-error-status-mapping.md)
§Decision 4–6, mantidas pelo ADR 3.9.0001): negações de autenticação e de autorização respondem com
corpo constante por faixa; ator cujo usuário sumiu é credencial inválida; unidade inexistente,
para quem não a enxerga, é o mesmo "não visível" de unidade alheia — "ausente" e "não é sua" têm de
ser a mesma resposta. **Exceção declarada e aceita:** a unicidade global de e-mail é checada antes
do escopo, então um ator de tenant pode saber que um endereço já existe em algum lugar (sem tenant,
id nem papel do dono) — fechar isso exigiria rever a unicidade global (idem, §4).

### 3.5 Provisionamento: quem cria o quê

**Regras canônicas:**

- **Só a plataforma cria restaurante, e o restaurante nasce com dono.** O `platform_admin` cria o
  restaurante **e** o seu primeiro `owner` num único ato atômico; nenhum caminho cria restaurante
  sem dono; o papel emitido é o literal `owner`, fixado no use case, nunca lido da requisição
  ([ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md)
  §1–§2). Sem isso o restaurante nasceria inoperável, porque o `platform_admin` não detém
  permissão de restaurante ([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md)
  §5). **Exceção declarada (Stage 13.5):** com o cadastro público ligado, a confirmação do e-mail do
  dono também cria restaurante e dono, sem ator, no mesmo ato atômico e com o mesmo literal `owner`
  ([ADR 13.5.0001](../../adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md)).
- **Acrescentar dono a restaurante existente** é rota de plataforma separada — suporte quando os
  donos perdem o acesso, e recuperação dos restaurantes criados antes do provisionamento composto
  ([ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md) §3).
- **São duas as rotas autenticadas que emitem papel sem a composição de §3.4**, ambas exigindo
  `manage_platform` e ambas emitindo o literal `owner` (idem, §3; supersessão parcial no
  [ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md)). A terceira é a
  confirmação do cadastro público, sem ator, acima. Rota nova que emita
  papel fora da composição exige ADR próprio dizendo qual garantia gasta (ADR 2.4.0003 §5).
- **Nenhuma rota emite `platform_admin`.** É essa a garantia real — não "a composição o proíbe"; o
  primeiro `platform_admin` é semeado fora da API, como raiz de confiança
  ([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §2, §2b; concept 2.4
  §5 regra 8).
- **O dono cria e gerencia as unidades** do seu restaurante (`manage_tenant`); o caminho endereça o
  restaurante como recurso de identity
  ([ADR 0.0.0005](../../adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md)
  §Decision, tabela de rotas).
- **Usuários de restaurante** são criados com senha (`POST /users`) ou convidados como conta
  pendente (§3.7), pela composição de §3.4. O **login de funcionário** é criado a partir do
  registro de staff, sempre como conta pendente de papel `employee`
  ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §1).
- **O dono provisionado é convidado, não recebe senha.** Nas duas rotas de plataforma o dono nasce
  como conta pendente (§3.7) e recebe o link de definição de senha por e-mail, enviado depois de a
  unidade comitar; nenhum corpo leva senha, e a plataforma nunca escolhe, conhece ou transporta a
  credencial do dono do tenant. Falha de envio propaga com o tenant comitado, e a recuperação é a
  redefinição pública ou, desde a issue #451, o conserto da conta pendente, abaixo
  ([ADR 0.0.0018](../../adr/0_0_0018-restaurant-owner-is-provisioned-by-invitation.md) §1–§4,
  que supera em parte o
  [ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md) §5).

**Edição de acesso** (`PATCH /users/{user_id}`, issue #328, [ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md)):

- **A regra é a da criação, dos dois lados.** Quem edita precisa poder criar a conta como ela **está**
  e como ela **ficaria**: gerente e RH editam gerente, RH e funcionário cujas unidades são todas
  suas; não tocam no dono, nem em conta com unidade alheia ou sem unidade (idem, §3).
- **Ninguém edita o próprio acesso** — nem para menos.
- **O restaurante não fica sem dono com conta ativa.** Dono só convidado não conta. Um dono nunca é
  o último a rebaixar outro (ele mesmo continua dono); a regra alcança o admin agindo como dono e
  as edições simultâneas, que entram em fila por restaurante (idem, §4).
- **Acesso que diminui derruba as sessões da conta**, na mesma unidade de trabalho; perder permissão
  ou unidade é diminuir, inclusive trocar uma unidade por outra. A decisão de acesso relê a conta a
  cada pedido, então o acesso novo vale na requisição seguinte (idem, §5).
- **Conta de outro restaurante e conta inexistente** são a mesma recusa de corpo constante.

**Desativar e reativar conta** (`POST /users/{user_id}/deactivation` e `/reactivation`, issue #259,
[ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)):

- **Quem**: o dono (e o admin agindo como dono), qualquer conta do restaurante; o RH, contas de
  gerente e de funcionário cujas unidades são todas suas. O RH não alcança outro RH, nem conta sem
  unidade (idem, §2).
- **Ninguém muda a situação da própria conta**, e o último dono que consegue entrar não é desativado:
  dono só convidado ou já desativado não conta. A fila por restaurante é a mesma da edição (§4–§5).
- **O acesso cai na hora**: as sessões são revogadas na mesma unidade de trabalho e o access token
  ainda não vencido deixa de valer, porque a decisão de acesso relê a conta (§6).
- **A conta desativada não entra, não renova, não redefine senha e não aceita convite**, e nenhuma
  resposta pública a distingue da conta que não existe (§7).
- **Reativar devolve a conta como era** — papel, vínculos, senha, convite em aberto —, sem devolver
  sessão nenhuma (§8).
- **O registro de funcionário não muda.** A pessoa segue ativa em staff e na escala; só deixa de
  receber o aviso de publicação por e-mail enquanto a conta estiver desativada (§9).

**Conserto da conta pendente** (issue #451, [ADR 0.0.0040](../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md)): só para a conta que ainda não definiu a senha e está
ativa; nos dois casos, todo link anterior deixa de valer.

- **A plataforma corrige o e-mail de um dono** (`PATCH /restaurants/{id}/owners/{user_id}`), na mesma conta
  e no mesmo restaurante, e o convite sai de novo por e-mail. Ela acha o dono no diretório de restaurantes,
  que traz os donos e a situação da conta. O e-mail que já é de outra conta tem a recusa que o convite de
  dono já dá à plataforma (idem, §2–§4).
- **Quem poderia criar a conta emite outro link** (`POST /users/{user_id}/setup-link`), para entregar em
  mãos: o requisito é o de criar aquele papel em cada unidade da conta. O admin agindo como dono não recebe o
  link da conta de um dono: entraria como ele, sem a marca do acesso (idem, §5–§6).

**Nome da conta** (issue #437, [ADR 0.0.0039](../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md)):

- **É opcional**, de 1 a 120 caracteres, guardado como foi escrito. Nenhuma regra de acesso o lê, e as
  contas anteriores seguem sem nome.
- **Entra junto com a conta**: cadastro público, convite, conta criada por outra pessoa, restaurante criado
  pela plataforma e login de funcionário, que copia o nome do registro. É cópia: renomear o registro
  depois não renomeia a conta (idem, §2–§3).
- **Só a própria pessoa troca ou apaga o nome** (`PUT /me/name`), e só o da própria conta (idem, §4).
- **Serve para dizer quem é a pessoa dentro do restaurante**, e não vai a log, mensagem de erro nem
  endereço de rota. A conta desativada guarda o nome, para o histórico continuar dizendo quem lançou
  (idem, "Personal data").

### 3.6 Login, sessão e janela de revogação

**Regras canônicas:**

- **E-mail é único globalmente**, não por tenant; a conta pertence a um tenant. Como o e-mail é
  normalizado (espaços nas pontas e caixa) no domínio, a unicidade não distingue maiúsculas
  (concept 2.2 §5 regra 4; `domain/value_objects/email.py`). É regra de **produto**
  ([ADR 3.9.0001](../../adr/3_9_0001-error-roots-by-meaning-status-by-map.md) §Decision 3).
  Consequência: o login pede só e-mail e senha — o tenant sai da conta
  (`AuthenticateUserCommand`, `application/dtos/commands.py`).
- **O login não revela se o e-mail existe.** E-mail inexistente e senha errada dão a mesma falha e
  nenhuma sessão, e o caminho do e-mail inexistente paga o mesmo custo de hash, para que o tempo
  não vire oráculo (concept 2.2 §5 regra 14).
- **As tentativas de login têm limite por minuto**, por endereço de rede e por endereço de rede com o
  e-mail, contado antes de procurar a conta. O e-mail nunca conta sozinho: quem só sabe o e-mail de
  alguém não tranca a conta dele. Vale também para o pedido de redefinição
  ([ADR 0.0.0038](../../adr/0_0_0038-login-attempts-are-limited-per-origin-and-new-passwords-have-a-minimum-length.md)
  §1–§2).
- **A senha em claro nunca é persistida nem devolvida** (concept 2.2 §5 regra 9). O algoritmo é
  argon2id (`roadmap.md` §"Premissas adotadas no Roadmap" › ROADMAP-4;
  [ADR 2.4.0004](../../adr/2_4_0004-security-adapter-parameters.md), com as fontes OWASP em
  `## References`).
- **Todo login abre exatamente uma sessão revogável.** A sessão guarda só a impressão do refresh
  token; vale do instante de emissão até a expiração, em intervalo semiaberto — no instante da
  expiração ela já expirou ([ADR 2.2.0001](../../adr/2_2_0001-revocable-refresh-session-port.md)
  §Decision; concept 2.2 §5 regras 10–11).
- **Revogar preserva o primeiro instante.** Revogar de novo é inócuo e não sobrescreve quando a
  sessão foi revogada — a perícia de um reuso depende disso (ADR 2.2.0001 §Decision).
- **Rotação com detecção de reuso.** Cada refresh revoga a sessão antiga e abre a nova; refresh de
  sessão **já revogada** é reuso e derruba **todas as sessões do usuário** — "família" é,
  literalmente, todas as sessões, porque a sessão não guarda linhagem nem causa de revogação. A
  checagem de revogada vem **antes** da de expirada: o token roubado e guardado é exatamente o
  revogado e expirado (concept 2.4 §5 regra 5; ADR 2.2.0001 §Decision). Rotação concorrente
  perdida também é reuso, falha fechada
  ([ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §1b).
- **Logout é idempotente e silencioso** — refresh desconhecido, expirado ou já revogado responde
  igual, para não virar oráculo de validade. Efeito declarado: reapresentar no refresh um token que
  saiu por logout conta como reuso (concept 2.4 §5 regra 6).
- **A janela de revogação é a vida do access token.** Revogar corta o refresh na hora; o access token
  já emitido vale até expirar — 15 minutos por padrão, configurável. Foi aceito pelo sponsor em
  2026-07-19 como a latência de revogação do sistema, sem introspecção por requisição
  ([ADR 2.5.0003](../../adr/2_5_0003-password-change-revokes-sessions.md) §Decision;
  [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md) §Decision 3).
  A exceção é a conta desativada: a decisão de acesso relê a conta e recusa o token na requisição
  seguinte ([ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) §6).
- **Prazos são configuração, não literal**: access, refresh, convite, redefinição e link entregue
  em mãos (concept 2.4 §5 regra 12; concept 2.5 §5 regra 15;
  [ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §3b).
  Os valores padrão vivem em `Settings`, não aqui.
- **Sessão expirada é expurgável; a retenção é decisão de quem chama** — o expurgo nunca toca sessão
  ainda válida, revogada ou não, e o limite é o mesmo semiaberto da expiração
  ([ADR 2.3.0004](../../adr/2_3_0004-session-retention-and-purge.md) §Decision).

### 3.7 Conta pendente, convite e definição de senha

**Regras canônicas:**

- **Conta pendente não tem senha utilizável.** Ela nasce com um hash aleatório sem pré-imagem
  conhecida — nunca com o hash de um literal do repositório, que viraria senha válida de todo convite
  pendente. Tentar logar nela é indistinguível de senha errada
  ([ADR 2.5.0004](../../adr/2_5_0004-unusable-hash-for-pending-accounts.md) §Decision; concept 2.5
  §5 regra 9).
- **Pendente é quem tem convite em aberto**: token de convite não consumido, mesmo vencido. É o que a
  listagem de contas mostra, e por isso o expurgo de tokens preserva o convite não consumido
  ([ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md) §2).
- **O token de setup é dedicado, persistido só por impressão e de uso único**; o uso único é uma
  transição atômica condicional: o segundo uso perde
  ([ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md) §1–§3). Cada token tem um
  **propósito** — convite ou redefinição (idem, §5).
- **Emitir invalida só os do mesmo propósito; redimir invalida todos.** Repedir redefinição deixa
  uma redefinição viva; uma redefinição pública **não** mata um convite pendente — senão qualquer um
  derrubaria o convite de qualquer vítima em loop
  ([ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md) §5). Convidar de novo o
  mesmo e-mail é recusado como e-mail já cadastrado e não emite token (concept 2.5 §5 regra 6; achado
  C5); o convite só sai de novo pelo conserto da conta pendente (§3.5), que invalida **todos** os links
  anteriores ([ADR 0.0.0040](../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md) §7).
- **O alvo vem só do token.** Quem define a senha é o usuário que o servidor gravou no token; nem o
  pedido nem o corpo nomeiam usuário (concept 2.5 §5 regra 10).
- **Definir a senha expulsa o acesso anterior:** revoga todas as sessões do usuário e invalida todos
  os seus outros tokens de setup, de qualquer propósito
  ([ADR 2.5.0003](../../adr/2_5_0003-password-change-revokes-sessions.md) §Decision). As quatro
  escritas (consumir, revogar, invalidar, gravar a senha) são atômicas desde a Stage 2.6
  ([ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §1); consumir vem primeiro, porque é ele que decide a corrida (§7, achado C3).
- **A senha nova tem de 12 a 128 caracteres, sem regra de composição**, em todo caminho que cria ou
  troca senha. Quem já tem conta entra com a senha que tem. A recusa vem antes de o token ser lido e
  não o gasta
  ([ADR 0.0.0038](../../adr/0_0_0038-login-attempts-are-limited-per-origin-and-new-passwords-have-a-minimum-length.md)
  §3–§5).
- **Definir a senha não autentica** — sem par de tokens na resposta, para o link não virar
  credencial de sessão (concept 2.5 §5 regra 14).
- **Toda falha de token é a mesma falha**: desconhecido, expirado, já consumido ou de usuário
  removido — inclusive este último, para não confirmar que a string era um token genuíno (concept
  2.5 §5 regra 16).
- **O pedido de redefinição é indistinguível**: e-mail cadastrado ou não produz a mesma resposta, e
  falha de envio nesse caminho é absorvida, senão o erro do provedor enumeraria contas. No convite,
  ao contrário, a falha de envio **propaga** — o ator autenticado precisa saber que o convite não
  saiu, e o caminho de recuperação é a redefinição (concept 2.5 §5 regras 7, 8, 13).
- **O segredo nunca sai por API, log ou URL de redirect** no convite por e-mail; o único lugar onde
  ele aparece é a mensagem (concept 2.5 §5 regra 1). **Exceção deliberada:** no login de
  funcionário com entrega em mãos, o link volta **uma vez** na resposta ao ator que acabou de ser
  autorizado com `manage_staff` e `manage_users` na unidade, e nunca mais
  ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §2,
  §5). **Segunda exceção:** a confirmação do cadastro público devolve o link a quem acabou de provar
  o acesso à caixa do dono
  ([ADR 13.5.0001](../../adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md)
  §4). **Terceira exceção:** o link emitido de novo para uma conta pendente volta uma vez a quem
  poderia criá-la ([ADR 0.0.0040](../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md) §5).
- **Não existe senha provisória.** O gestor escolhe o canal (e-mail ou em mãos), não a credencial;
  a troca "obrigatória" é estrutural, porque o segredo entregue só define senha
  ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) §1–§2).
  O link em mãos tem janela própria e mais longa que a do convite por e-mail (idem, §3b).
- **Provisionar e entregar são atos separados** em identity, para que staff grave o vínculo do
  registro entre os dois; o formato do link é de identity — staff nunca o conhece (idem, §3–§4).
- **O envio de e-mail é port compartilhado**, genérico (destinatário, assunto, corpo), sem
  vocabulário de convite ([ADR 2.5.0001](../../adr/2_5_0001-email-sender-in-shared.md) §Decision).

### 3.8 Atomicidade das escritas de identity

- **O que precisa ser atômico roda numa unidade de trabalho de identity**, aberta pelo use case em
  volta **só** das escritas — leituras, checagens e hash antes; efeitos irreversíveis depois
  ([ADR 2.6.0001](../../adr/2_6_0001-identity-unit-of-work-port-and-ambient-connection.md) §1–§2).
  Os cinco use cases que escrevem mais de uma vez — definir senha, convidar, provisionar conta,
  pedir redefinição e a rotação de refresh — mais o provisionamento de restaurante com dono
  ([ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §1; [ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md)
  §1).
- **E-mail sai depois do commit** — rollback não "desenvia" e-mail
  ([ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §3).
- **Não há transação entre bounded contexts.** As travessias staff → identity (criar login,
  desligar) mantêm ordem e janelas declaradas; a conta órfã em identity quando a gravação de staff
  falha continua janela declarada (idem, §2).
- **Inserir não é sobrescrever.** Gravar uma chave que já existe é colisão, não atualização; e
  impressão de refresh repetida é sinal de reuso, distinto de colisão de id
  ([ADR 2.3.0003](../../adr/2_3_0003-add-is-insertion-not-upsert.md) §Decision 1–3).

### 3.9 Fronteiras com os outros BCs

- **Uma porta só: o módulo da fachada.** Outro BC alcança identity só por
  `application/facade.py`, in-process, com tipos primitivos, que repassa os erros de identity sem
  traduzir; é o padrão de toda travessia in-process futura
  ([ADR 3.5.0001](../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md) §1–§4). A fachada **não
  autoriza as próprias operações** — leitura vigente da propriedade "a fachada não autoriza"
  desde a nota de supersessão parcial de 2026-11-02 no ADR 3.5.0001. Em `develop` em 2026-11-02 o
  módulo tem duas classes: `IdentityFacade` (provisionar conta, enviar convite, revogar todas as
  sessões, consultar o papel de uma conta) e `IdentityAccessFacade`, que **expõe** a decisão de
  acesso de §3.4 a outro BC
  ([ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
  §Decision 2) — no mesmo módulo para que a aresta continue sendo um par nomeado.
- **A guarda de acesso de staff** é port do próprio staff
  ([ADR 3.4.0001](../../adr/3_4_0001-staff-owned-access-guard-port.md) §Decision 1–2), implementado
  por `LocalAccessGuard` em `staff/adapters/out/identity/` sobre a fachada de acesso — não mais no
  composition root, que só faz a fiação
  ([ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md)
  §Decision 1, 5, que supera o ADR 3.4.0001 §Decision 3 e fecha o ADR 3.5.0001 §Decision 5). O
  adapter não traduz exceção nenhuma, resolve o tenant omitido como o do ator e nega ator sem tenant
  (idem, §Decision 4).
- **Desligar no staff não desativa a conta.** O desligamento revoga as sessões do login **só**
  quando o registro é a fonte do acesso — registro ativo, sem outro registro ativo da mesma unidade
  com o mesmo login, e login de papel `employee`; a conta continua existindo e autenticando
  ([ADR 3.8.0001](../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md)
  §1–§4, que supera em parte o
  [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md)). Desativar
  conta é ato separado de identity (§3.5), nunca consequência do desligamento (ADR 3.8.0001 §4), e
  não desliga ninguém no staff ([ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) §9).
- **O fuso da unidade é de identity** — `Unit.timezone`, chave IANA, padrão `America/Sao_Paulo`,
  lido por port pelos outros BCs
  ([ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md) §Decision). Existe desde
  a issue #198: coluna `units.timezone`, com o padrão gravado nas unidades anteriores a ela;
  informado (opcional) na criação da unidade; chave fora da base IANA recusada na criação
  (`Unit.create`, `InvalidTimezoneError`). A leitura não reconfere a chave: pertencer à base
  depende do `tzdata` do processo, e uma chave gravada que saia dela não pode derrubar a
  autorização da unidade ([ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md)
  §"Nota — o fuso é conferido na criação, não na reidratação"). Outro BC o lê pela
  `IdentityUnitFacade`, endereçada pelo par (tenant, unidade): unidade de outro tenant responde
  como inexistente.
- **Staff e scheduling estendem o vocabulário de permissões** por decisão registrada em ADR (§3.2);
  a teoria de quem faz o quê **dentro** deles vive nos seus docs
  ([`workforce.md`](../staff/workforce.md) §4; [`shift-scheduling.md`](../scheduling/shift-scheduling.md)
  §4).

---

## 4. Particularidades por papel — visão consolidada

| Papel | Em identity |
|---|---|
| **admin de plataforma** | Sem tenant, sem vínculo. Só `manage_platform`: provisiona restaurante com dono e acrescenta dono a restaurante existente. Enxerga qualquer unidade (bypass), mas não detém permissão de restaurante. Não é criável pela API ([ADR 2.1.0002](../../adr/2_1_0002-platform-admin-without-tenant.md); [ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md); [ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §2b). |
| **dono (owner)** | Todas as unidades do tenant, sem vínculo. Cria unidades (`manage_tenant`) e usuários de qualquer papel de restaurante, inclusive outro dono (§3.4). Lista todas as contas e edita o acesso, desativa ou reativa qualquer uma, menos a própria (§3.5). |
| **gerente (manager)** | Só as unidades de que é membro. Cria e convida gerente, RH e funcionário nessas unidades; não cria dono ([ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) §2). Lista as contas dessas unidades e edita as que poderia criar (§3.5). |
| **RH (hr)** | Como o gerente em identity, e além dele desativa e reativa contas de gerente e funcionário das suas unidades (§3.5; [ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md)); diverge também nos produtos vendidos e na escala ([ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md); [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md)). |
| **funcionário (employee)** | Só as unidades de que é membro; lê a própria escala, a configuração de escala e os módulos ligados; opera o cardápio e os pedidos em mesa da unidade (§3.2); não gerencia nada ([ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md) §3, §5). |

---

## 5. Lacunas declaradas

Pontos em que os insumos ratificados **não fixam** a regra. Nenhum é decidido aqui; cada um tem a
sua âncora de origem.

- **Autenticidade do ator nos use cases de identity** — para os outros BCs a fachada recusa o ator
  forjado (§3.4), mas os use cases de identity recebem só o identificador: um driver em processo que
  os chame direto com o de um `platform_admin` passa ([ADR 0.0.0020](../../adr/0_0_0020-identity-use-cases-authorize-their-own-target.md)
  §Consequences). O seed do primeiro `platform_admin`, que não tem ator que o autorize, fica para a
  Stage que o criar.
- **Vincular login existente a registro de staff** (editar as unidades de um usuário entrou pela
  issue #328, §3.5) — o gerente ou dono que também trabalha na escala
  — issue #107; a regra de fim de vínculo a aplicar é a do
  [ADR 3.8.0001](../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md) §5.
- **Usuário de papel escopado sem vínculo** — nada exige que gerente, RH ou funcionário nasça com
  ao menos uma unidade; criado assim, ele não enxerga nada. Nenhuma fonte decide se isso é
  permitido (concept 2.2 §5 regra 7 não o trata).
- **Permissões de escala no mapa de identity** — as três famílias decididas pelo
  [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md) ainda não estão em
  `Permission`/`_ROLE_PERMISSIONS`; os nomes e o mapa são da borda HTTP de scheduling
  ([`shift-scheduling.md`](../scheduling/shift-scheduling.md) §4).
- **Fuso da unidade** — `Unit.timezone` entrou pela issue #198 (§3.9;
  [ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md), nota 2026-11-23). A
  `IdentityUnitFacade` está montada no `composition_root`, e os primeiros consumidores são
  timeclock (Stage 7.4, ADR 7.4.0002) e delivery (Stage 12.2); o port de leitura do fuso nasce com
  cada um dos seguintes (hub). Editar o fuso de uma unidade já criada tem use case e rota desde a
  issue #236, e o nome, desde a #451, na mesma rota.
- **Distinguir a causa da revogação** — logout reapresentado conta como reuso porque a sessão não
  guarda causa nem linhagem; distinguir exige campo novo (concept 2.4 §5 regra 6).
- ~~**Link perdido sem e-mail**~~ — fechada pela issue #451: quem poderia criar a conta pendente emite outro
  link (§3.5; [ADR 0.0.0040](../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md) §5).
- **Conta órfã de identity** quando a gravação de staff falha depois de provisionar o login —
  janela declarada; a recuperação depende de "vincular login existente"
  ([ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §2; issue #107).
- **Trilha de auditoria das alterações de acesso** — o `overview.md` §3 ("RBAC") a lista no escopo
  da fundação; nenhum ADR ou Stage de identity a modelou. A edição de acesso deixa uma linha de log
  (ids e papéis, sem e-mail), que não é trilha consultável.
- **Agendamento do expurgo de sessões** e **recusa no boot de segredo de desenvolvimento** —
  escalados para o deploy (Step 6)
  ([ADR 2.3.0004](../../adr/2_3_0004-session-retention-and-purge.md) §Decision;
  [ADR 2.4.0004](../../adr/2_4_0004-security-adapter-parameters.md) §Decision).

---

## 6. Evoluções previstas (não-escopo v1)

Registradas para que o modelo v1 não as bloqueie:

- **Papel por unidade** — como atributo do vínculo, sem refazer a forma
  ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md); concept 2.1 §7).
- **Auto-cadastro do dono e cobrança** — Step 13; tende a tornar a rota de plataforma secundária
  (issue #114, §Incerteza).
- **Introspecção do access token por requisição** — a sessão já viaja nas claims para que ela entre
  sem remodelar o port (concept 2.4 §5 regra 13).
- **Assinatura assimétrica do access token** e **verificador separado do emissor** — quando surgir
  um segundo verificador
  ([ADR 2.4.0004](../../adr/2_4_0004-security-adapter-parameters.md);
  [ADR 2.4.0002](../../adr/2_4_0002-decode-extends-token-issuer.md)).
- **Ports assíncronos** — só com necessidade medida; migração mecânica e localizada
  ([ADR 2.2.0004](../../adr/2_2_0004-synchronous-port-signatures.md) §Decision).

---

## 7. Registro da consolidação (2026-11-02)

**Decisão de status.** Este doc nasce `accepted` sem rodada própria de ratificação: ele só consolida
regras que ADRs `accepted` e concepts de Stages `done` já decidiram, e o sponsor delegou ao
orquestrador as decisões de produto da issue #30. Nenhuma regra sem fonte entrou; o que faltava
virou lacuna (§5).

**Achados — contradições e desatualizações nas fontes** (registrados na issue #30; este doc não
reescreve ADR nem concept — a disposição de cada um está no próprio item):

- **C1 — numeração das decisões de kickoff diverge entre as fontes.** O mesmo número e a mesma
  data nomeiam coisas diferentes dentro do repo: o ADR 2.1.0001 §Context diz "Kickoff decision #1
  (2026-07-16): a user has a single role" e o ADR 2.2.0001 §Context diz "Kickoff decision #1
  (2026-07-16 …) settled … refresh token persisted and rotated"; o ADR 3.5.0003 chama o mesmo
  refresh de "Kickoff decision #4", e o concept 2.1 §7 usa "kickoff #4" para "papel fixo →
  conjunto de permissões". A lista do kickoff não vive no repositório, então o número não é âncora
  estável.
  Este doc não cita kickoff por número; cita o concept ou o ADR que registrou a decisão.
  **Resolvido na issue #129 (PR #153):** a lista vive em [`overview.md`](../../overview.md) §3
  "Decisões de kickoff (2026-07)", com a numeração canônica (o refresh é a decisão #4; papel único,
  a #1; os cinco papéis, a #10). A colisão vinha das Stages 2.1/2.2, que numeraram pela posição na
  lista das issues #17 e #20; a nota "Numeração legada" da mesma seção mapeia essas citações. Os
  ADRs 2.2.0001 e 2.2.0002 ganharam banner de errata datado de 2026-11-09 (append-only, CONVENTIONS
  §5), e o docstring de `role.py` cita overview §3 e a decisão #10.
- **C2 — comentário do mapa de papéis desatualizado.** `role.py` dizia que a Stage 4.x "não pode
  conceder a `hr` nenhuma permissão sobre a escala" (ADR 3.4.0006 §3), restrição superada em parte
  pelo [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md): `hr` recebe a
  leitura. É o arquivo que quem estender o mapa lê. **Resolvido na issue #127 (PR #152):** o
  comentário de `role.py` diz que `hr` não recebe permissão de **escrita** sobre a escala e **lê**
  a escala das unidades de que é membro, citando o ADR 4.1.0004 ao lado do ADR 3.4.0006 §3; o mapa
  não mudou.
- **C3 — ADR 2.5.0003 justifica a ordem pela ausência de transação, que deixou de ser verdade.** O
  §Decision diz que não há unidade de trabalho cobrindo as quatro escritas; desde o
  [ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)
  §1 há, e a troca foi declarada no código (falha parcial agora desfaz também a revogação; a ordem
  ficou redundante, não errada — docstring de `set_password_with_token.py`). A regra (definir senha
  revoga sessões e tokens) continua valendo. **Resolvido na auditoria do PR #125:** o ADR 2.5.0003
  ganhou `## Supersessão parcial` datada de 2026-11-02 (append-only, CONVENTIONS §5).
- **C4 — a fachada de identity ainda aponta para a #49** como a razão de não autorizar, quando a
  decisão vigente é o ADR 0.0.0014 §4 / issue #115 — já rastreado pela issue #77 (o ponteiro
  sobreviveu à reescrita do docstring da fachada no PR #124). **Resolvido na issue #77 (PR
  #130):** os docstrings da fachada, de `get_account_role.py` e do gateway de staff citam o ADR
  0.0.0014 §4 / issue #115 e o ADR 3.7.0001; o ADR 3.5.0001 ganhou banner de errata datado de
  2026-11-02 (append-only, CONVENTIONS §5).
- **C5 — ADR 2.5.0002 §5 descreve um reconvite que não existe.** "Re-inviting leaves exactly one
  live invitation" supõe que convidar de novo emite token; o concept 2.5 §5 regra 6 (e a regra 13)
  fixa que convidar o mesmo e-mail responde como e-mail já cadastrado e não emite nada. A regra
  de invalidação por propósito vale; o exemplo do ADR é que não tem caminho. **Resolvido na issue
  #128 (PR #149):** o ADR 2.5.0002 ganhou banner de errata datado de 2026-11-09 (append-only,
  CONVENTIONS §5) — reconvidar responde 409 sem emitir token; a invalidação por propósito governa
  a redefinição e qualquer emissão futura de convite a usuário existente.

---

## 8. Referências

### Âncoras internas (fontes ratificadas — passo 1 da barra de fontes)

- [`overview.md`](../../overview.md) — §3 Escopo ("Fundação SaaS multi-tenant", "RBAC", login
  opcional), §9 Glossário ("Tenant", "Função"), §10 Referências (fontes de segurança e
  multi-tenancy da borda, consumidas pelo ADR 0.0.0005).
- [`roadmap.md`](../../roadmap.md) — §Step 2 (Stages 2.1–2.6), §"Premissas adotadas no Roadmap"
  (ROADMAP-3 tenancy row-level, ROADMAP-4 JWT + argon2), §Step 4 › nota 2026-09-14 (lacuna do fuso).
- Concepts das Stages `done` de identity: `docs/stages/2.1-identity-domain/concept.md` §5, §7;
  `docs/stages/2.2-identity-application/concept.md` §5; `docs/stages/2.4-identity-http/concept.md`
  §5; `docs/stages/2.5-email-invite/concept.md` §5.
- [`workforce.md`](../staff/workforce.md) — §3.8 (fronteira staff↔identity), §4 (RBAC no staff).
- [`shift-scheduling.md`](../scheduling/shift-scheduling.md) — §3.10.2 (fronteira com identity),
  §4 (RBAC na escala).
- [ADR 0.0.0003](../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md) — contrato da
  categoria `domain/` que este doc instancia.
- [ADR 0.0.0005](../../adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md) — o
  tenant vem do token, salvo quando o BC é dono do recurso (§3.4).
- [ADR 0.0.0014](../../adr/0_0_0014-restaurant-provisioning-creates-its-owner-in-one-unit.md) —
  restaurante e dono provisionados numa unidade de trabalho; duas rotas emitem `owner` (§3.5).
- [ADR 0.0.0016](../../adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md) —
  fachada de acesso (`IdentityAccessFacade`), `authorize_at_boundary` e o `AccessGuard` de staff
  como adapter fora do composition root (§3.4, §3.9).
- [ADR 0.0.0035](../../adr/0_0_0035-listing-accounts-and-editing-role-and-units.md) — listar as contas, situação da conta e
  edição de papel e unidades (§3.2, §3.3, §3.5, §3.7).
- [ADR 0.0.0036](../../adr/0_0_0036-account-deactivation-is-a-flag-every-access-path-reads.md) —
  desativar e reativar conta (§3.2, §3.5, §3.6, §3.9).
- [ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) — três agregados,
  vínculo mínimo, dois eixos (§3.1–§3.3).
- [ADR 2.1.0002](../../adr/2_1_0002-platform-admin-without-tenant.md) — `platform_admin` sem
  tenant (§3.1).
- [ADR 2.2.0001](../../adr/2_2_0001-revocable-refresh-session-port.md) — sessão revogável por
  impressão, busca não filtrante (§3.6).
- [ADR 2.2.0002](../../adr/2_2_0002-authorization-two-axes-fail-closed.md) — ordem normativa da
  autorização, falha fechada (§3.4).
- [ADR 2.2.0003](../../adr/2_2_0003-application-errors-in-identity-hierarchy.md) — `superseded`
  pelo ADR 3.9.0001; citado só como antecessor (§3.2).
- [ADR 2.2.0004](../../adr/2_2_0004-synchronous-port-signatures.md) — ports síncronos (§6).
- [ADR 2.3.0001](../../adr/2_3_0001-integration-tests-require-real-postgres.md) — técnico
  (integração contra Postgres real); listado para completar o inventário de ADRs de identity, sem
  regra de domínio.
- [ADR 2.3.0002](../../adr/2_3_0002-identity-schema-tenant-and-constraints.md) — vínculo entre
  tenants irrepresentável; sessão sem tenant próprio (§3.1).
- [ADR 2.3.0003](../../adr/2_3_0003-add-is-insertion-not-upsert.md) — inserir não é sobrescrever
  (§3.8).
- [ADR 2.3.0004](../../adr/2_3_0004-session-retention-and-purge.md) — expurgo de sessões
  expiradas (§3.6).
- [ADR 2.3.0005](../../adr/2_3_0005-names-persisted-verbatim.md) — nomes verbatim (§3.1).
- [ADR 2.4.0001](../../adr/2_4_0001-http-error-status-mapping.md) — respostas que não viram
  oráculo; unicidade global de e-mail como sinal aceito (§3.4).
- [ADR 2.4.0002](../../adr/2_4_0002-decode-extends-token-issuer.md) — emissor e verificador no
  mesmo port (§6).
- [ADR 2.4.0003](../../adr/2_4_0003-authorization-composition-at-boundary.md) — composição na
  borda, "não se concede o que não se detém", nenhuma rota emite `platform_admin` (§3.4, §3.5).
- [ADR 2.4.0004](../../adr/2_4_0004-security-adapter-parameters.md) — argon2id, JWT HS256, refresh
  de 256 bits; fontes OWASP no `## References` (§3.6).
- [ADR 2.5.0001](../../adr/2_5_0001-email-sender-in-shared.md) — port de e-mail compartilhado
  (§3.7).
- [ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md) — token de setup dedicado,
  de uso único, por propósito (§3.7).
- [ADR 2.5.0003](../../adr/2_5_0003-password-change-revokes-sessions.md) — definir senha revoga
  sessões e tokens (§3.7; achado C3).
- [ADR 2.5.0004](../../adr/2_5_0004-unusable-hash-for-pending-accounts.md) — hash inutilizável na
  conta pendente (§3.7).
- [ADR 2.6.0001](../../adr/2_6_0001-identity-unit-of-work-port-and-ambient-connection.md) — unidade
  de trabalho de identity (§3.8).
- [ADR 2.6.0002](../../adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md) —
  escopo da unidade, sem transação entre BCs, e-mail depois do commit, rotação perdida é reuso
  (§3.6, §3.8).
- [ADR 3.4.0001](../../adr/3_4_0001-staff-owned-access-guard-port.md) — port de guarda de acesso de
  staff e as suas quatro leis; o §Decision 3 (montagem no composition root) superado pelo ADR
  0.0.0016 (§3.9).
- [ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md) — permissões de
  staff; hr ≡ manager no staff (§3.2).
- [ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) —
  permissões tenant-wide (§3.4).
- [ADR 3.5.0001](../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md) — fachada de identity;
  §Decision 5 fechado pelo ADR 0.0.0016 (§3.9).
- [ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) —
  conta pendente e link entregue em mãos (§3.5, §3.7).
- [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md) — a conta
  permanece no desligamento; a desativação adiada lá é a do ADR 0.0.0036 (§3.5, §3.6).
- [ADR 3.7.0001](../../adr/3_7_0001-every-staff-use-case-authorizes-its-own-target.md) — staff
  autoriza dentro do use case; a forma de referência que identity adotou na Stage 2.7 (§3.4).
- [ADR 0.0.0020](../../adr/0_0_0020-identity-use-cases-authorize-their-own-target.md) — todo use
  case que age por um ator autoriza o próprio alvo; inventário e exclusões nomeadas de identity
  (§3.4, §5).
- [ADR 2.7.0001](../../adr/2_7_0001-identity-authorizes-through-a-narrow-port.md) — o port do
  autorizador, o use case próprio do convite de dono e a fachada que só provisiona `employee`
  (§3.4, §5).
- [ADR 3.8.0001](../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md) — o
  desligamento revoga só o acesso que o registro concede (§3.9).
- [ADR 3.9.0001](../../adr/3_9_0001-error-roots-by-meaning-status-by-map.md) — negação de acesso e
  unicidade global de e-mail são erros de domínio (§3.2, §3.6).
- [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md) — famílias de permissão
  de escala; hr lê (§3.2).
- [ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md) — fuso da unidade em
  identity (§3.9, §5).
- [ADR 13.6.0001](../../adr/13_6_0001-enabled-modules-are-a-versioned-choice-read-against-the-code-list.md)
  — módulos ligados por restaurante: todo papel lê, só o dono muda, e só o menu depende deles (§3.2).
- [ADR 0.0.0040](../../adr/0_0_0040-a-pending-account-is-repaired-in-place.md) — conserto da conta pendente: e-mail do dono e link de definição de senha emitido de novo (§3.5,
  §3.7).

### Fontes primárias externas

Nenhuma fonte nova entrou neste doc. As fontes primárias de segurança (OWASP Password Storage e
JSON Web Token Cheat Sheets, RFC 8725, RFC 6819, RFC 6750) e de multi-tenancy da borda (Hardy,
OWASP API1:2023, OWASP ASVS, Azure, AWS, Auth0) vivem no `## References` dos ADRs 2.4.0001, 2.4.0004 e
0.0.0005, e em `overview.md` §10 — citadas por ponteiro, não copiadas.
