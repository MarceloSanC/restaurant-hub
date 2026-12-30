---
title: Domínio staff/workforce — equipe da unidade (teoria canônica)
description: Camada teórica do subdomínio workforce do BC staff — fundamentos, língua ubíqua, regras canônicas e invariantes de funcionário, função, jornada, preferência, indisponibilidade, cópia entre unidades e fronteira com identity
when-use: Consultar antes de escrever o concept.md de qualquer Stage do Step 3 (3.1–3.8) ou de qualquer Stage futura que toque o BC staff; é a base que os concepts consomem em vez de re-derivar
keywords: [domain, staff, workforce, funcionario, funcao, jornada, sob-demanda, intermitente, preferencia-turno, indisponibilidade, copia-unidade, identity-gateway, lingua-ubiqua, ciclo-de-vida, desligamento, recontratacao, cadastro-minimo, homonimos, wall-clock, fuso-da-unidade, rbac]
status: accepted
created_at: 2026-07-23
updated_at: 2026-12-29
bounded_context: staff
subdomain: workforce
references:
  - ../scheduling/shift-scheduling.md
  - ../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md
  - ../../adr/2_1_0001-identity-aggregates-and-membership.md
  - ../../adr/2_3_0005-names-persisted-verbatim.md
  - ../../adr/2_5_0002-dedicated-single-use-setup-token.md
  - ../../adr/2_5_0004-unusable-hash-for-pending-accounts.md
  - ../../adr/3_1_0001-workforce-gate-modeling-decisions.md
  - ../../adr/3_1_0002-minimal-employee-record-attributes.md
  - ../../adr/3_1_0003-job-function-lifecycle-soft-state.md
  - ../../adr/3_1_0004-shift-preference-scope-and-cardinality.md
  - ../../adr/3_1_0005-naive-wall-clock-unavailability-datetimes.md
  - ../../adr/3_1_0006-employee-function-set-cardinality.md
  - ../../adr/3_2_0003-copy-employee-full-duplication.md
  - ../../adr/3_2_0005-job-function-has-no-lifecycle-state.md
  - ../../adr/3_2_0006-employee-lifecycle-and-guarded-deletion.md
  - ../../adr/3_2_0007-terminated-employee-remains-editable.md
  - ../../adr/3_4_0005-repeated-copy-remains-a-declared-limit.md
  - ../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md
  - ../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md
  - ../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md
  - ../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md
  - ../../adr/3_5_0003-termination-revokes-sessions-account-remains.md
  - ../../adr/3_5_0004-user-id-as-nullable-opaque-column.md
  - ../../adr/3_7_0001-every-staff-use-case-authorizes-its-own-target.md
  - ../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md
  - ../../adr/3_10_0001-login-link-transitions-by-conditional-write.md
  - ../../adr/3_10_0002-existing-account-eligibility-by-email.md
  - ../../adr/3_11_0001-job-function-unit-enablement-model.md
  - ../../adr/3_11_0002-employee-holds-only-functions-enabled-in-its-unit.md
  - ../../adr/0_0_0023-rename-and-delete-job-function-need-reach-over-its-units.md
  - ../../adr/0_0_0043-a-staff-record-that-another-module-cites-is-not-deleted.md
  - ../../adr/4_1_0003-v1-validation-policy-set-defaults-and-modes.md
  - ../../adr/4_1_0004-hr-reads-schedules-in-member-units.md
  - ../../adr/4_1_0005-unit-timezone-owned-by-identity.md
  - ../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md
  - ../../adr/0_0_0025-one-login-per-unit-is-a-partial-unique-index.md
---

# Domínio staff/workforce — equipe da unidade

> **Camada teórica** ([ADR 0.0.0003](../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md)):
> este doc fixa o *o quê* e o *porquê* do subdomínio — conceitos, regras canônicas, invariantes e
> língua ubíqua. **Não é spec de implementação**: schemas, tabelas, endpoints e edge cases vivem no
> `technical.md` + código de cada Stage. Onde os insumos ratificados não fixam uma regra, o ponto é
> registrado como **lacuna para o concept da Stage** — nunca decidido aqui.

---

## 1. Propósito e escopo

O subdomínio **workforce** cobre a teoria da **equipe da unidade** de um restaurante (tenant):

- o **registro de funcionário** por unidade, seu **ciclo de vida** (desligamento, recontratação e
  remoção definitiva) e sua relação com a **pessoa** (login/User de identity);
- a **função de trabalho** customizável por restaurante;
- o **perfil de jornada** (fixa × sob demanda) e a **carga semanal contratada**;
- a **preferência de turno** por períodos nomeados do dia;
- os períodos de **indisponibilidade**;
- a **cópia de funcionário entre unidades** do mesmo restaurante;
- a **fronteira com identity** (login opcional criado pelo gerente).

É a base que os `concept.md` das Stages 3.1–3.8 consomem — e que os Steps 4 (scheduling) e 5
(auto-preenchimento) leem como insumo (a carga contratada, a preferência e a indisponibilidade são
os dados que a escala valida e a justiça distributiva persegue).

**Fora do escopo deste subdomínio** (fronteiras negativas ratificadas):

- **Escala, demanda, vaga, alocação** — pertencem ao BC `scheduling` (Step 4). Roadmap 3.2
  `non_goals` ("noção de escala/demanda (Step 4)").
- **Dinheiro / folha / valorização de horas** — fora da v1 do produto inteiro. Overview §3 "Fora do
  escopo"; kickoff #11.
- **Regras trabalhistas como validação** (descanso entre jornadas, tetos de horas, antecedência de
  convocação) — são **validações configuráveis por restaurante** no domínio de scheduling
  (Stage 4.2); a teoria correspondente pertence ao doc de domínio do gate do Step 4. Overview §6.
  O staff sustenta os **dados** que essas validações leem (carga, indisponibilidade), não o
  comportamento.
- **Funcionário consultando a própria escala** — Step 4. Roadmap 3.5 `non_goals`.

---

## 2. Língua ubíqua

Termos ratificados por pesquisa de mercado (overview §9 Glossário; fontes setoriais de §10 —
válidas para **nome**, não para regra) e pelas decisões de kickoff:

| Termo | Definição |
|---|---|
| **Funcionário** (registro) | Cadastro de uma pessoa como membro da equipe de **uma unidade**. É o objeto que o staff gerencia; distinto da **pessoa** (ver §3.1). |
| **Função** | Papel de **trabalho** (cozinheiro, atendente, faxineiro...), **100% customizável por restaurante** — nada pré-determinado. A demanda da escala (Step 4) é definida por função. Overview §3, §9. |
| **Papel** (de acesso) | Conceito de **identity**, não de staff: conjunto **fechado e fixo** de 5 papéis RBAC (dono, gerente, RH, funcionário, admin de plataforma). **Função ≠ Papel**: função é trabalho e é customizável; papel é acesso e é fixo. Overview §3 (RBAC); kickoff #10. |
| **Jornada fixa** | Perfil de carga com **carga horária semanal contratada** (determinada). Overview §3, §9; kickoff #5. |
| **Sob demanda** | Perfil de carga de quem atua **quando acionado** — extra, gerente, dono. Overview §3, §9. |
| **Intermitente** | Designa **apenas o contrato CLT específico** (art. 443 §3º). **"Sob demanda" ≠ "intermitente"** — ver §3.4. Overview §9. |
| **Extra** | Pessoa sob demanda acionada para cobrir turno / reforçar a equipe (freelancer de diária — termo consagrado no setor). Overview §9. |
| **Turno** | Faixa de horário demandada/trabalhada num dia (ex.: 16h–00h). Conceito consumido aqui só como *preferência nomeada*; a faixa concreta pertence a scheduling. Overview §9. |
| **Períodos nomeados do dia** | manhã / tarde / noite / madrugada — o vocabulário da preferência de turno. Kickoff #6. |
| **Setor** | Área da operação (cozinha, salão, bar, caixa...); preferido a "praça". Termo **ratificado no glossário, mas fora da v1 do staff** — nenhuma feature o exige (ver §5). Overview §9. |
| **Indisponibilidade** | Período em que o funcionário não pode ser escalado (férias, atestados na v1). Overview §3. |
| **Demanda / Vaga** | Necessidade de N pessoas de uma função num turno de um dia — **pertence a scheduling**; listado aqui só para delimitar a fronteira. Overview §9. |
| **Tenant** | Um restaurante cliente da plataforma, isolado dos demais; unidades pertencem ao tenant. Overview §9, §3. |

---

## 3. Conceitos e regras canônicas

### 3.1 Pessoa × registro de funcionário

**Regra canônica:** o **registro de funcionário é por unidade**; a **pessoa (login/User) é global**.

- O e-mail/User é único e global na plataforma (kickoff #2); o registro de
  funcionário existe no escopo de **uma unidade** de um tenant.
- **Unidades não compartilham funcionários** — não se enxergam; o cadastro pode ser **copiado**
  para outra unidade (ver §3.7). Overview §3.
- A **mesma pessoa pode ter vários registros de funcionário** (um por unidade), todos apontando
  para o **mesmo User** — compatível com o vínculo user↔unidade n:n `UnitMembership`
  ([ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md));
  [ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md) (decisão iii).
- O vínculo do registro com um login (`user_id`) é **opcional** e é uma **decisão explícita por
  registro** (ver §3.8). Overview §3; roadmap 3.5.
- Staff persiste sob isolamento **row-level por `tenant_id`** num único Postgres (ROADMAP-3) —
  invariante de tenancy herdado da fundação, não regra própria deste subdomínio.

**Invariantes:**
- Um registro de funcionário pertence a exatamente **uma unidade** de exatamente **um tenant**.
- Nenhuma operação de staff atravessa unidades implicitamente — só a cópia explícita (§3.7).

**Ciclo de vida do registro** (decidido pelo **sponsor** na Stage 3.2 —
[ADR 3.2.0006](../../adr/3_2_0006-employee-lifecycle-and-guarded-deletion.md) e
[ADR 3.2.0007](../../adr/3_2_0007-terminated-employee-remains-editable.md); 2026-08-08/09):

- O registro carrega um **estado ativo × inativo**, com duas transições explícitas —
  **desligamento** (sai da equipe) e **recontratação** (volta). Ambas são **idempotentes no
  valor**: repetir a transição já vigente não é erro.
- **O desligado não é inerte:** desligar **retira o registro da listagem da unidade por
  default** (a listagem só o devolve sob pedido explícito de incluir inativos). Sem esse estado,
  quem saiu continuaria aparecendo no seletor de escala do Step 4 e seria escalável.
- **O histórico sobrevive ao desligamento** — o registro continua legível por id, continua
  referenciando suas funções e **continua bloqueando a remoção delas** (§3.2). É o que o hub de
  análise lê (previsto × realizado por unidade).
- **A remoção definitiva existe e é guardada**, para o cadastro criado por engano: só é aceita
  na ausência de referências ao registro e de login vinculado a ele (§3.8;
  [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md) §1b). Desligamento e remoção são atos **distintos** — um
  preserva a história, o outro a apaga.
- **O desligado permanece editável, e nenhuma edição o reativa** (ADR 3.2.0007): corrigir o
  cadastro de quem saiu não é o mesmo ato que recontratá-lo, e o sistema não obriga um para
  conseguir o outro. A reativação é **explícita** e só acontece pela transição de recontratação.

> **Nota (2026-11-23) — issue #242:** a regra vale também **sob concorrência**. O estado ativo tem
> escrita própria no repositório: a edição de cadastro não o grava, e só o desligamento e a
> recontratação o escrevem. Uma edição que leu o registro antes de uma recontratação (ou de um
> desligamento) e grava depois não desfaz a transição — antes, a última escrita vencia também
> sobre o estado ([ADR 3.10.0001](../../adr/3_10_0001-login-link-transitions-by-conditional-write.md),
> nota de 2026-11-23).

> **Nota (2026-09-14) — gate do Step 4:** o registro **desligado some de todas as telas de escala**
> (escala vigente, calendário, "minha escala", escalas anteriores, imagem, e-mail) — inclusive as
> suas alocações passadas. Nada é escrito em scheduling no desligamento: staff só marca o estado, e
> toda leitura de scheduling **reconcilia na leitura** consultando o estado atual do registro. O
> histórico continua no banco ("o histórico sobrevive" vale para os dados) e volta a ser visível
> com a **página de histórico de funcionários** (evolução prevista). A guarda de remoção definitiva
> é mantida por um port de consulta reverso, sem foreign key entre BCs. Decisão do sponsor —
> [ADR 4.1.0006](../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md);
> teoria em `docs/domain/scheduling/shift-scheduling.md` §3.4.

**Invariantes:**
- Todo registro está em exatamente um dos dois estados; nasce **ativo**.
- Nenhuma operação de edição do registro altera o estado — só as duas transições o alteram.
- Remoção definitiva é recusada enquanto houver referência ao registro ou login vinculado a ele.
  Contam a alocação em qualquer escala e o vínculo com o ponto (issue #194,
  [ADR 0.0.0043](../../adr/0_0_0043-a-staff-record-that-another-module-cites-is-not-deleted.md)).

**Atributos cadastrais mínimos do registro**
([ADR 3.1.0002](../../adr/3_1_0002-minimal-employee-record-attributes.md); conjunto de funções:
[ADR 3.1.0006](../../adr/3_1_0006-employee-function-set-cardinality.md)):

- **O que identifica o registro é o seu id**, opaco — nunca o nome. O nome **não** é chave: dois
  registros com o mesmo nome na mesma unidade, ou no mesmo tenant, são legítimos (homônimos
  existem — dois "João Silva" na mesma cozinha).
- **Nome:** texto livre, **não-vazio** — ao menos um caractere que não seja espaço em branco; a
  validação não altera o valor guardado — e persistido **verbatim**, sem normalização silenciosa
  ([ADR 2.3.0005](../../adr/2_3_0005-names-persisted-verbatim.md)).
- **Sem contato, documento, data de admissão ou observações na v1.** Nenhuma feature v1 os lê (o
  login da Stage 3.5 colhe o e-mail na hora e o guarda em identity — §3.8), e dado pessoal sem
  consumidor é superfície de LGPD sem valor (overview §6). Acrescentar qualquer um deles depois é
  **evolução aditiva**, não mudança de forma do registro.
- **Funções do registro: conjunto não-vazio.** O registro referencia **ao menos uma** função
  (§3.2), só por id; uma função só é o caso particular. Decisão do **sponsor** (2026-07-28). Toda
  função referenciada **existe no tenant do registro** — a validade referencial é uma das três
  regras entre agregados que sobreviveram na Stage 3.2
  ([ADR 3.2.0005](../../adr/3_2_0005-job-function-has-no-lifecycle-state.md), decisão 2). No
  Step 4/5 o registro casa com vagas de **qualquer** das suas funções; registro sem função não
  existe. Alocá-lo fora delas é **exceção manual** da escala — aceite consciente de um aviso no
  modo default (`warn`), recusa se o restaurante configurar `block` —, que não altera o cadastro
  (`docs/domain/scheduling/shift-scheduling.md` §3.6.7).
- O restante do que o registro carrega tem casa própria neste doc: perfil de jornada (§3.3),
  preferência de turno opcional (§3.5), indisponibilidades (§3.6), estado do ciclo de vida
  (acima) e vínculo opcional com login (§3.8).

**Invariantes:**
- O registro é identificado só pelo id; o nome é não-vazio e **não** é único — nem na unidade, nem
  no tenant.
- Todo registro referencia ao menos uma função, e toda função referenciada existe no tenant do
  registro.

> **Lacuna fechada (2026-10-21) —
> [ADR 3.1.0002](../../adr/3_1_0002-minimal-employee-record-attributes.md):** os **atributos
> cadastrais mínimos** do registro ("nome, contato, o que identifica o registro dentro da
> unidade") eram lacuna aberta deste doc — lacuna fechada pela Stage 3.1 em
> 2026-07-27 com o cadastro mínimo acima: só o nome, sem unicidade e sem contato; a identidade é o
> id. A **cardinalidade das funções do registro**, que este doc nem chegou a registrar como lacuna,
> saiu da mesma Stage como fork e foi decidida pelo sponsor em 2026-07-28
> ([ADR 3.1.0006](../../adr/3_1_0006-employee-function-set-cardinality.md)).

### 3.2 Função de trabalho (JobFunction)

**O que é:** o papel de trabalho que o restaurante define para sua operação. **Nada é
pré-determinado** — o gerente cria as funções que a operação dele usa. Overview §3, §9.

**Regras canônicas:**
- **Escopo: o restaurante (tenant), não a unidade.** Overview §3 ("customizável por
  restaurante"). Consequência estrutural: a cópia de funcionário entre unidades (§3.7)
  permanece coerente — a função referenciada existe na unidade destino sem recriação.
- **Atributos mínimos:** nome. A "parametrização" de função citada no
  overview §3 (demanda por função × faixa) é definição da demanda da escala e pertence a
  **scheduling**, não a staff.
- **Nome único no restaurante, persistido verbatim** — sem normalização silenciosa (trim/case
  aplicados às escondidas); a unicidade é sobre o valor tal como o usuário digitou
  ([ADR 2.3.0005](../../adr/2_3_0005-names-persisted-verbatim.md)).
- **Setor NÃO é atributo da função na v1** — termo ratificado no glossário sem feature que o
  exija (overview §9; ver §5).

**Ciclo de vida:** a função **não tem estado** — nem ativo/inativo, nem transições de
ativação/desativação. Função que ninguém usa é **inerte** e simplesmente permanece no catálogo;
quem não a quer mais **a remove**. A **remoção é o único caminho de saída** e é **guardada**:
recusada enquanto **qualquer** funcionário do tenant a referenciar — **inclusive um funcionário
desligado** (§3.1), porque o registro dele sobrevive ao desligamento.

**Invariantes:**
- Nome de função é único dentro do tenant (comparação verbatim).
- A função não carrega estado de ciclo de vida.
- Remoção de função referenciada por qualquer funcionário do tenant (ativo ou desligado), ou
  pedida em qualquer escala dele, é recusada.

> **Lacuna fechada (2026-08-09) —
> [ADR 3.2.0005](../../adr/3_2_0005-job-function-has-no-lifecycle-state.md):** o **ciclo de vida
> da função** era lacuna aberta deste doc ("há alternativa real: soft-state × hard-delete") e foi
> fechado **duas vezes**, em direções opostas. A Stage 3.1 a fechou com estado soft
> ativo/inativo ([ADR 3.1.0003](../../adr/3_1_0003-job-function-lifecycle-soft-state.md)); a
> Stage 3.2 — a que pagaria a conta desse estado — devolveu a questão ao **sponsor**, que
> decidiu em 2026-08-08 pela **ausência de ciclo de vida** (regra canônica acima). O ADR 3.2.0005
> **supersede** o 3.1.0003, cujo corpo fica preservado como registro histórico
> (`status: superseded`). A **remoção guardada** é a única parte do 3.1.0003 que sobreviveu, com
> racional próprio restated no 3.2.0005.

> **Nota (2026-11-16) — habilitação por unidade (Stage 3.11, issue #41;
> [ADR 3.11.0001](../../adr/3_11_0001-job-function-unit-enablement-model.md)):** a regra
> "Escopo: o restaurante (tenant), não a unidade" **continua valendo para o dono** — a função
> pertence ao restaurante — e ganhou um refinamento: a função diz **em quais unidades vale**. Não é
> reversão (mudar o dono para a unidade foi a leitura rejeitada pelo sponsor na issue #41). O que
> passa a ser regra canônica:
> - **Habilitação:** a função vale em **todas as unidades** do restaurante (inclusive as que forem
>   criadas depois) **ou** num **conjunto não-vazio** de unidades. Função habilitada em nenhuma
>   unidade não existe: quem não a quer mais a remove (ciclo de vida, acima). As funções anteriores
>   à Stage 3.11 valem em todas as unidades.
> - **Listagem:** o catálogo do restaurante mostra todas as funções e onde cada uma vale; a
>   listagem de **uma unidade** mostra só as habilitadas nela.
> - **Nome:** segue único **no restaurante** (invariante acima, inalterada). Uma função que já
>   existe em outra unidade é **habilitada** na unidade que precisa dela, não recriada com o mesmo
>   nome.
> - **Quem pode:** criar ou habilitar numa unidade exige gerir o catálogo **naquela unidade** (o
>   gerente alcança as unidades de que é membro); tirar a função de uma unidade exige o mesmo sobre
>   ela; criar para, ou mudar de/para, **todas as unidades** exige alcance sobre o restaurante
>   inteiro (`manage_tenant`, hoje do dono). Renomear e remover seguem com o alcance do catálogo do
>   restaurante.
> - **Funcionário × unidade:** um registro só detém funções habilitadas **na sua unidade**
>   ([ADR 3.11.0002](../../adr/3_11_0002-employee-holds-only-functions-enabled-in-its-unit.md)).
>   Criar o registro ou atribuir funções com uma função que não vale na unidade é recusado; tirar a
>   função de uma unidade em que algum registro — ativo ou desligado — a detém também.
>
> A consequência sobre a cópia entre unidades está na nota de §3.7.

> **Nota (2026-11-23) — renomear e remover também exigem alcance (issue #207;
> [ADR 0.0.0023](../../adr/0_0_0023-rename-and-delete-job-function-need-reach-over-its-units.md)):**
> a frase "Renomear e remover seguem com o alcance do catálogo do restaurante", da nota acima,
> deixou de valer. Renomear ou remover uma função age em **toda unidade em que ela vale**, e exige
> por isso o mesmo alcance que criar para essas unidades: gerir o catálogo em cada uma delas, ou o
> alcance sobre o restaurante inteiro (`manage_tenant`, hoje do dono) quando a função vale em
> todas. O gerente de uma unidade não renomeia nem remove função que vale em outra unidade que ele
> não enxerga — e, com isso, remover e recriar deixou de ser caminho para tirar uma função de uma
> unidade alheia. Função que vale em todas as unidades (inclusive todas as anteriores à Stage 3.11)
> é renomeada e removida pelo dono. As regras de ciclo de vida acima (remoção guardada por qualquer
> registro, ativo ou desligado) não mudam.

### 3.3 Perfil de jornada: fixa × sob demanda

**Regra canônica:** todo funcionário tem exatamente **um perfil de jornada**, de dois tipos
(overview §3, §9; roadmap 3.1):

**(a) Jornada fixa** — carga horária determinada.

- A carga é **UMA carga semanal contratada, em horas** (número positivo) por funcionário.
  Kickoff #5; [ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md) (decisão ii).
- **Semântica única do número** (ADR 3.1.0001, decisão ii): o mesmo valor é lido de duas formas por consumidores
  distintos —
  1. **base da validação de carga** configurável do restaurante (Stage 4.2, `workload_policy`);
  2. **alvo de justiça distributiva** do auto-preenchimento (Step 5).
- O **teto de horas NÃO é dado do staff**: é política de validação configurável do restaurante
  (Stage 4.2, `max_hours_policy` — política **distinta** da de carga). Staff guarda a carga
  contratada; scheduling configura o teto (ADR 3.1.0001, decisão ii).

**(b) Sob demanda** — atuação quando acionado; cobre **extra, gerente e dono** que entram na
operação. Overview §3, §9.

- A atuação de quem é sob demanda classifica-se **apenas** como **"conta ou não para a carga
  contratada"** — uma classificação, **sem valor monetário** (fora da v1; ver §5). Kickoff #11;
  overview §3 "Fora do escopo". Decisão já resolvida no kickoff — este doc a honra, não a reabre.

> **Nota (2026-09-13) — gate do Step 4:** a classificação "conta ou não para a carga contratada"
> é atributo da **alocação** (Step 4), declarada pelo editor, com default "conta" — não da
> atuação do sob demanda em si. Ela existe na alocação de qualquer perfil, mas só a política de
> carga do **jornada fixa** a lê; o sob demanda **não tem carga** (invariante abaixo), logo para
> ele a marca não tem efeito de validação. Decisão do sponsor —
> [ADR 4.1.0003](../../adr/4_1_0003-v1-validation-policy-set-defaults-and-modes.md) (d);
> teoria em `docs/domain/scheduling/shift-scheduling.md` §3.4.

**Invariantes:**
- Perfil de jornada é exclusivo: fixa **ou** sob demanda, nunca ambos, nunca nenhum.
- Jornada fixa exige carga semanal contratada > 0 (horas).
- Perfil sob demanda **não** carrega carga contratada nem valor monetário.

> **Lacuna fechada (2026-10-21) —
> [ADR 3.1.0004](../../adr/3_1_0004-shift-preference-scope-and-cardinality.md) (a):** se o
> funcionário **sob demanda** também declara preferência de turno era lacuna aberta deste doc — o
> kickoff #5 prende a preferência à jornada fixa ("carga = horas/semana + preferência de turno"), e
> o overview §3 a lista junto do perfil de jornada em geral. O concept da Stage 3.1 a fechou em
> 2026-07-27 pela fonte mais alta, o overview: **os dois perfis podem declarar**. A preferência é
> atributo do **registro**, não do perfil — trocar fixa ↔ sob demanda não a apaga —, e a regra
> canônica mora em §3.5. O kickoff #5 continua honrado: a jornada fixa segue sendo "horas/semana +
> preferência"; a decisão só não **nega** o mesmo sinal a quem é sob demanda (o extra que só
> trabalha à noite é exatamente o caso que a lógica de transbordo do auto-preenchimento quer
> conhecer).

### 3.4 Fronteira terminológica — o contrato intermitente da CLT

**O produto NÃO modela o contrato legal de trabalho intermitente.** Os perfis de jornada do §3.3
são **operacionais** (como a pessoa atua na escala), não jurídicos (que contrato ela assinou). O
glossário separa de propósito: *"'Intermitente' designa apenas o contrato CLT específico"*
(overview §9).

A fronteira, com a fonte primária verificada (Planalto, 2026-07-23):

- **CLT, art. 443, § 3º** (incluído pela Lei nº 13.467/2017): *"Considera-se como intermitente o
  contrato de trabalho no qual a prestação de serviços, com subordinação, não é contínua, ocorrendo
  com alternância de períodos de prestação de serviços e de inatividade, determinados em horas, dias
  ou meses, independentemente do tipo de atividade do empregado e do empregador, exceto para os
  aeronautas, regidos por legislação própria."*
- **CLT, art. 452-A** (incluído pela Lei nº 13.467/2017): o contrato intermitente é **escrito, com
  valor da hora**; a convocação exige pelo menos **três dias corridos** de antecedência (§ 1º —
  corridos, não úteis); o empregado responde em **um dia útil**, e o silêncio presume recusa (§ 2º);
  o período de inatividade **não** é tempo à disposição (§ 5º).
- A **MP 808/2017 caducou** em 23/04/2018 (Ato Declaratório CN nº 22/2018): suas redações
  alternativas (ex.: resposta em 24h; arts. 452-B a 452-H) **não vigem**. Redação vigente = Lei
  13.467/2017.

**Consequências para o domínio:**

- Um funcionário **sob demanda** no produto **pode ou não** ter contrato intermitente na vida real
  — o produto não sabe nem precisa saber na v1. Colar a base legal do intermitente sobre o perfil
  sob demanda seria um erro de modelagem — o glossário (overview §9) separa os dois vocabulários
  de propósito.
- Se o restaurante adota o contrato intermitente, as regras dele (ex.: antecedência de convocação
  do art. 452-A § 1º) entram como **validação configurável por restaurante** no scheduling
  (overview §6 — CLT não é hard-coded; a fonte sustenta o *default* e os limites, nunca
  comportamento imutável). A teoria dessas validações pertence ao **doc de domínio de scheduling**
  (gate do Step 4), não a este doc (roadmap, Stage 4.2).

### 3.5 Preferência de turno

**Regra canônica:** a preferência de turno do funcionário é expressa em **períodos nomeados do
dia** — **manhã, tarde, noite, madrugada**. Kickoff #6.

- **É do registro, vale para os dois perfis e é opcional**
  ([ADR 3.1.0004](../../adr/3_1_0004-shift-preference-scope-and-cardinality.md) (a)): jornada fixa
  e sob demanda podem declará-la do mesmo jeito (§3.3). **Não declarar** é estado legítimo e quer
  dizer *indiferente* — para o auto-preenchimento, o funcionário pode ser escalado em qualquer
  período.
- **Declarada, é um conjunto não-vazio de períodos** (ADR 3.1.0004 (b)): um período só é o caso
  particular, e "tarde e noite" é expressável. Declarar os quatro equivale, no efeito, a não
  declarar, mas continua sendo uma declaração explícita. Não existe preferência vazia — dizer
  "nenhum período" é não declarar.
- **As fronteiras horárias dos períodos NÃO pertencem ao staff.** O BC staff guarda **só os
  períodos nomeados**; o mapeamento período → faixas de horário concretas é responsabilidade do
  **scheduling** (Step 4), onde vive a configuração por restaurante. Âncoras: roadmap 3.2
  `non_goals` ("noção de escala/demanda (Step 4)"); Stage 4.2 do roadmap (as políticas configuráveis
  por restaurante vivem em scheduling).
- Consumidores: o auto-preenchimento respeita a preferência (overview §3 — "respeita carga,
  preferência de turno e indisponibilidade"). É **sinal soft** (afinidade, justiça), não restrição
  rígida: bloquear é papel da indisponibilidade (§3.6), e a semântica do casamento pertence ao
  Step 5 (ADR 3.1.0004).

**Invariantes:**
- A preferência, quando declarada, é um subconjunto **não-vazio** do conjunto fechado {manhã,
  tarde, noite, madrugada}.
- A preferência é independente do perfil de jornada: trocar o perfil não a altera.

> **Lacuna fechada (2026-10-21) —
> [ADR 3.1.0004](../../adr/3_1_0004-shift-preference-scope-and-cardinality.md) (b):** a
> **cardinalidade** da preferência ("um período por funcionário ou vários?") era lacuna aberta
> deste doc. O concept da Stage 3.1 a fechou em 2026-07-27 com o **conjunto não-vazio** — a forma
> geral, que o Step 5 consome sem conversão e da qual o período único é caso particular (a UI pode
> começar com seleção única). A ausência de preferência é "não declarada", nunca um conjunto vazio.

### 3.6 Indisponibilidade

**O que é:** período em que o funcionário não pode ser escalado. Na v1 cobre **férias e
atestados** (overview §3) — casos absolutos, não recorrentes.

**Regras canônicas:**
- **Granularidade DATA-HORA** ([ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md),
  decisão i — sponsor, 2026-07-23): um período de
  indisponibilidade é um intervalo **instante-início → instante-fim**; **dia inteiro é caso
  particular** (00:00 → 00:00 do dia seguinte). Racional: é a forma geral que o Step 4 consome sem
  conversão (validação alocação × indisponibilidade) e atende ao critério de escalabilidade
  progressiva; a UI pode começar oferecendo só dias inteiros.
- **Invariante de não-sobreposição por funcionário** (roadmap, Stage 3.1 — descrição humana:
  "indisponibilidades não sobrepostas"): dois períodos de
  indisponibilidade do **mesmo funcionário** não se sobrepõem. **Definição de sobreposição:** os
  intervalos são **semi-abertos** `[início, fim)` — dois intervalos se sobrepõem sse
  `início_A < fim_B` **e** `início_B < fim_A`. Consequência: períodos **adjacentes** (fim de um ==
  início do outro) **não** se sobrepõem — terminar às 14:00 e começar às 14:00 é válido. Semântica
  semi-aberta ratificada no ADR 3.1.0001 (decisão i).
- **Interpretação temporal: relógio de parede no fuso da unidade.** O fuso é configurável por
  unidade (overview §6); os instantes de indisponibilidade de um funcionário são **horário de
  parede** (*wall-clock*) do fuso da unidade do seu registro — o fato declarado ("indisponível das
  08:00 às 12:00 do dia 14") é **local**, não um instante absoluto. Representação: datetimes
  **ingênuos**, sem fuso; valor com fuso é recusado na construção. O **domínio** do staff **nunca
  converte** para instante absoluto: quando é preciso converter, converte quem conhece o fuso da
  unidade — um consumidor como o scheduling ou, se um dia for preciso, um adapter
  ([ADR 3.1.0005](../../adr/3_1_0005-naive-wall-clock-unavailability-datetimes.md)).
- **Recorrência fora da v1**: o overview §3 delimita o caso de uso a períodos absolutos
  (férias, atestados); recorrência ("toda segunda de manhã") é **evolução aditiva** (ver §5) — o
  modelo de intervalo instante→instante não a bloqueia.

**Invariantes:**
- `início < fim` (intervalo não vazio).
- Períodos do mesmo funcionário não se sobrepõem (definição semi-aberta acima).
- Os limites são horário de parede da unidade, sem fuso — nunca um instante absoluto.

> **Nota (2026-10-21) — reconciliação com o
> [ADR 3.1.0005](../../adr/3_1_0005-naive-wall-clock-unavailability-datetimes.md):** o bullet
> "Interpretação temporal" dizia só que os instantes "são interpretados no fuso da unidade" — frase
> que admitia também a leitura que o ADR **descartou** (guardar instante absoluto, em UTC ou com o
> fuso da unidade). O que vale é o relógio de parede, e é ele que torna a regra estável: corrigir o
> fuso de uma unidade **não desloca** o que o gerente declarou (08:00 continua 08:00 local). O fuso
> mora **fora do staff** — o dono é o `Unit` de identity
> ([ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md)) —, e a validação de
> escala cruza indisponibilidade × alocação **sem conversão**, porque as duas são relógio de parede
> da mesma unidade (`docs/domain/scheduling/shift-scheduling.md` §3.6.6, §3.9).

### 3.7 Cópia de funcionário entre unidades

**Regra canônica:** copiar um funcionário para outra unidade do mesmo restaurante **duplica o
registro** — não compartilha, não vincula, não vaza. Overview §3 ("o cadastro pode ser copiado
para outra unidade"); roadmap 3.2 (DoD: "cópia entre unidades duplica cadastro sem vazar dados
entre unidades").

- Após a cópia, os dois registros são **independentes**: alterar um não altera o outro.
- **A cópia NÃO carrega o `user_id`** — o vínculo com login é decisão explícita **por registro**
  (Stage 3.5); a mesma pessoa pode acabar com vários registros apontando para o mesmo User via
  vínculos explícitos, nunca por arrasto da cópia.
  [ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md) (decisão iii).
- **A cópia leva o registro inteiro**, com lista de exclusão **fechada**
  ([ADR 3.2.0003](../../adr/3_2_0003-copy-employee-full-duplication.md)): nome, perfil de jornada,
  preferência de turno, conjunto de funções, **indisponibilidades** e **estado do ciclo de vida**
  (§3.1) viajam como estão; só três coisas não viajam — a identidade (id novo), a unidade (a de
  destino) e o vínculo com login (nunca, bullet acima). A indisponibilidade viaja porque é fato da
  **pessoa** (férias, atestado), não da unidade: descartá-la deixaria o funcionário escalável na
  unidade destino durante as próprias férias. Os instantes copiados mantêm a leitura de **relógio
  de parede** (§3.6): entre unidades de fusos distintos, "dia 10 às 00:00" é o dia 10 local em cada
  uma.
- As **funções tenant-scoped** (§3.2) tornam a cópia coerente: a função referenciada já existe no
  restaurante inteiro — não é preciso recriá-la na unidade destino (overview §3; ver §3.2).
- A cópia é sempre **dentro do mesmo tenant** (unidades do mesmo restaurante) — decorre do
  isolamento de tenant (§3.1); não existe cópia cross-tenant. Copiar exige poder gerir a equipe
  **nas duas** unidades: o destino é alvo de autorização tal como a origem, e é essa autorização
  que recusa um destino de outro tenant, inexistente ou fora do alcance de quem copia
  (ADR 3.4.0005; `docs/stages/3.6-staff-http/concept.md` §5.6). Desde a Stage 3.7 a autorização
  dupla é da **operação**, não só da borda HTTP: vale para quem quer que chame a cópia
  ([ADR 3.7.0001](../../adr/3_7_0001-every-staff-use-case-authorizes-its-own-target.md) §3).
- **Copiar para a própria unidade de origem é recusado** (ADR 3.2.0003): a operação é para *outra*
  unidade, e o gêmeo na mesma unidade seria indistinguível do original — nomes não são únicos
  (§3.1).
- **Repetir a cópia para o mesmo destino é limite declarado, não guardado:** gera dois registros no
  destino. Uma guarda exigiria registrar de onde a cópia veio — um **vínculo** entre os registros,
  que esta seção proíbe ("não vincula") —, e a heurística "nome já existe no destino" recusaria
  homônimos legítimos (ADR 3.2.0003;
  [ADR 3.4.0005](../../adr/3_4_0005-repeated-copy-remains-a-declared-limit.md)).

> **Nota (2026-10-21) — reconciliação com o
> [ADR 3.2.0003](../../adr/3_2_0003-copy-employee-full-duplication.md):** esta seção nomeava uma
> única exclusão — o `user_id` — e silenciava sobre três pontos que a Stage 3.2 teve de fixar: se
> as indisponibilidades viajam com a cópia, o que acontece quando o destino é a própria unidade de
> origem e o que acontece com a cópia repetida. Os três bullets acima registram o que o ADR
> decidiu; a borda HTTP manteve o limite declarado, sem guarda de duplicidade (ADR 3.4.0005), e a
> unidade destino passou a ser autorizada tal como a de origem (bullet do mesmo tenant, acima).

> **Nota (2026-11-16) — cópia e habilitação por unidade (Stage 3.11;
> [ADR 3.11.0002](../../adr/3_11_0002-employee-holds-only-functions-enabled-in-its-unit.md)):** o
> bullet "As funções tenant-scoped tornam a cópia coerente" valia porque toda função valia em toda
> unidade. Com a habilitação por unidade (nota de §3.2), a cópia é coerente **quando todas as
> funções do registro valem na unidade destino**. Se alguma não vale, a cópia é **recusada** e nada
> é gravado: ela não habilita a função no destino (quem copia gere a equipe, não o catálogo), não
> copia sem a função (a lista de exclusão do ADR 3.2.0003 continua fechada) e não cria o registro
> assim mesmo. O caminho é habilitar a função na unidade destino e repetir a cópia. O resto desta
> seção — o que viaja, as três exclusões, a autorização das duas unidades — não muda.

### 3.8 Fronteira com identity — login opcional do funcionário

O staff **consome** identity; a teoria de identity (agregados, membership, tokens) vive nos ADRs
do BC identity e **não é reescrita aqui** — este doc só fixa a fronteira.

**Regras canônicas:**
- **Login é opcional** e criado pelo gerente ("criar login para este funcionário"). Overview §3;
  roadmap 3.5.
- **Criar login significa**: criar User com papel **employee** no tenant + vínculo à unidade
  (membership) + gravar o `user_id` no registro de funcionário — via port `IdentityGateway`
  (in-process). O vínculo foi entregue pela **Stage 3.5**. Roadmap 3.5;
  [ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) (membership;
  `link_to_unit` barra platform_admin e cross-tenant).
- **Dois caminhos, o gerente escolhe por funcionário**: (a) **convite por e-mail** ou (b) o
  **mesmo link de definição de senha, entregue em mãos**. Não existe senha provisória: o gestor
  nunca conhece a senha da pessoa, e a troca é estrutural, porque o segredo entregue só serve para
  definir a senha. Overview §3; decisão derivada do kickoff, com a forma fixada pelo
  [ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) (nota
  de 2026-09-26 abaixo).
- **O vínculo é definido uma única vez e só num registro ativo:** registro já vinculado recusa um
  segundo login, e registro desligado recusa criar login — criar login é conceder acesso, e o
  desligamento cortou o acesso que o registro concede. É o único ato que o desligado editável
  (§3.1) não aceita. Não há "desvincular" nem "vincular login existente" na v1
  ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md);
  [ADR 3.5.0004](../../adr/3_5_0004-user-id-as-nullable-opaque-column.md)).
- **Conta pendente de senha usa hash inutilizável** (`unusable_hash`, nunca hash de literal do
  repositório) e a senha só é definida via **token de setup dedicado e de uso único** — teoria em
  [ADR 2.5.0004](../../adr/2_5_0004-unusable-hash-for-pending-accounts.md) e
  [ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md); referenciada, não
  duplicada.

> **Nota (2026-09-26): reconciliação pós-execução da Stage 3.5.** O que a Stage fixou onde as
> regras acima ainda falavam por antecipação:
>
> - **O caminho (b) não é "senha provisória com troca obrigatória": é o mesmo link de
>   definição de senha do convite, entregue em mãos** (impresso, QR, mensagem) com prazo
>   próprio e mais longo (`handover_link_ttl_hours`, 168h contra 72h do e-mail) — o gestor
>   nunca conhece nem transporta a senha da pessoa
>   ([ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md)).
>   Link perdido só é recuperável pelo pedido público de redefinição de senha, que exige e-mail
>   funcional; para quem não tem e-mail, link perdido ou vencido é **beco sem saída declarado** —
>   o reenvio seguro depende de identity distinguir conta pendente de conta ativa, o que ainda não
>   existe (ADR 3.5.0002, §Negative).
> - **"Via port `IdentityGateway`" passou a ter forma:** identity expõe uma **fachada** in-process
>   e o gateway de staff a consome — a única aresta entre os dois bounded contexts, nomeada no
>   contrato de import ([ADR 3.5.0001](../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md)).
>   Criar o login exige **`manage_staff` e `manage_users`** sobre a unidade do registro.
> - **Desligar corta o acesso; remover recusa o vinculado.** O desligamento revoga as sessões
>   vivas do login **antes** de gravar; a conta continua existindo e continua podendo autenticar
>   (o que ela alcança é decisão da autorização). Um registro com login **não é removido** —
>   desliga-se primeiro; não há "desvincular" em v1
>   ([ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md)).
> - **O `user_id` é coluna anulável e opaca** em `employees`, sem FK, `UNIQUE` ou índice; a
>   cópia entre unidades **não o carrega** (§3.7)
>   ([ADR 3.5.0004](../../adr/3_5_0004-user-id-as-nullable-opaque-column.md)).
>
> **Nota (2026-10-19): alcance do corte no desligamento (Stage 3.8).** O bullet "Desligar corta
> o acesso" acima vale quando o registro é a fonte do acesso do login. Desde a Stage 3.8 o
> desligamento revoga as sessões **só quando valem as três condições**:
>
> - o registro desligado **estava ativo** (desligar de novo não derruba sessões abertas depois);
> - **nenhum outro registro ativo da mesma unidade** aponta para o login — se houver, é ele que
>   ainda concede o acesso. Só a unidade: a regra de §3.1 ("nenhuma operação de staff atravessa
>   unidades implicitamente") foi mantida literal, e a pessoa com registro em outra unidade loga
>   de novo;
> - o login é **de funcionário** — gerente, dono ou RH vinculado a um registro de escala tira a
>   autoridade do papel, não do registro, e não perde as sessões.
>
> O desligamento **nunca** desativa a conta, nem quando a desativação de conta existir. A regra é
> de "o vínculo ativo de um registro termina", não só do desligamento: qualquer operação futura que
> encerre o vínculo (desvincular, revincular a outro login) aplica o mesmo corte
> ([ADR 3.8.0001](../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md),
> decisão 5).

> **Nota (2026-11-23): gestão do vínculo de login (Stage 3.10).** O bullet "O vínculo é
> definido uma única vez e só num registro ativo" e a frase "Não há 'desvincular' nem
> 'vincular login existente' na v1" valiam até a Stage 3.10. Desde ela:
>
> - **Vincular uma conta que já existe** (R18) liga ao registro sem login a conta do
>   restaurante nomeada pelo e-mail — o gerente ou dono que também trabalha na escala. A
>   conta precisa ser do restaurante do registro e alcançar a unidade dele (membro dela,
>   ou o dono, que enxerga todas); conta de outro restaurante, de administrador da
>   plataforma ou sem alcance recebe a mesma recusa de uma conta inexistente. O vínculo
>   não cria membership nem muda o papel da conta.
> - **Trocar o login** (R19) põe outra conta existente no lugar, numa operação só;
>   **desvincular** (R20) tira o login — também de um registro desligado, o caminho para
>   remover um registro que recebeu login por engano.
> - **Um login por unidade:** vincular e trocar recusam a conta que já está em outro
>   registro da mesma unidade (ativo ou desligado).
> - **Registro desligado continua sem receber login**, nem conta existente; e o
>   desligamento passou a conferir o vínculo que leu — um vínculo criado no meio faz o
>   desligamento ser recusado, em vez de deixar o registro desligado e vinculado.
> - **Toda transição que encerra um vínculo ativo** (desligar, trocar, desvincular) corta
>   o acesso pela mesma regra do desligamento, num ponto único.
>
> Vincular, trocar e desvincular exigem as mesmas duas permissões de criar login
> ([ADR 3.10.0001](../../adr/3_10_0001-login-link-transitions-by-conditional-write.md);
> [ADR 3.10.0002](../../adr/3_10_0002-existing-account-eligibility-by-email.md)).

> **Nota (2026-11-23): um login por unidade, imposto pelo banco (issue #241).** A regra "um
> login por unidade" da nota acima era checada lendo a unidade antes de gravar, e dois
> vínculos simultâneos da mesma conta em dois registros da unidade podiam passar os dois.
> Desde a issue #241 o banco a impõe: o segundo é recusado com a mesma resposta. Por isso o
> bullet "O `user_id` é coluna anulável e opaca [...] sem FK, `UNIQUE` ou índice" vale agora
> **entre unidades** — dentro de uma unidade, o mesmo login não fica em dois registros, ativos ou
> desligados. Com isso, "nenhum outro registro ativo da mesma unidade aponta para o login" (nota
> de 2026-10-19) é sempre verdade para um registro vinculado, e o desligamento não precisa mais
> consultá-lo
> ([ADR 0.0.0025](../../adr/0_0_0025-one-login-per-unit-is-a-partial-unique-index.md)).

---

## 4. Particularidades por caso de uso — visão RBAC

Quem faz o quê no staff (papéis de **acesso** de identity aplicados a este subdomínio):

| Papel | No subdomínio workforce |
|---|---|
| **dono (owner)** | Gerencia a equipe; visibilidade **bypassa** memberships (enxerga todas as unidades do tenant). ADR 2.1.0001 (eixo de visibilidade); kickoff #1 e #9. |
| **gerente (manager)** | Gerencia a equipe das unidades das quais é membro (escopado às memberships). ADR 2.1.0001 (escopo por membership); ADR 3.4.0006 (gerente e RH nas unidades de que são membros). O **catálogo de funções**, que é do restaurante (§3.2), ele gerencia sem nomear unidade — a permissão do catálogo é *tenant-wide* ([ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md)). *(Nota 2026-11-23: criar, mudar unidades, renomear e remover uma função exigem alcance sobre as unidades em que ela vale — renomear e remover desde a issue #207 ([ADR 0.0.0023](../../adr/0_0_0023-rename-and-delete-job-function-need-reach-over-its-units.md)); função que vale em todas as unidades é do dono. Ver §3.2. Consequência: num restaurante de **uma unidade só**, o gerente não renomeia nem remove **nenhuma** das funções anteriores à Stage 3.11 — todas valem em todas as unidades —, nem consegue restringi-las à unidade dele; a pergunta ao sponsor é a issue #248.)* |
| **RH (hr)** | Em identity, coincide com o gerente (mesmo MANAGE_USERS); **no staff também coincide** — mesmas permissões e mesmo alcance do gerente: os registros das unidades das quais é membro, **sem** alcance cross-unidade, e o catálogo de funções do restaurante inteiro ([ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md); ADR 3.4.0008). A divergência que o kickoff #10 previu existe, mas é de **família de operação** e mora na **escala** (Step 4): o RH mexe no cadastro; mexer na escala é do gerente e do dono, e o RH só a lê (ADR 4.1.0004; ver a lacuna fechada abaixo). Kickoff #10; `src/restaurant_hub/features/identity/domain/value_objects/role.py` (manager e hr com as mesmas permissões de staff — `MANAGE_STAFF` e `MANAGE_JOB_FUNCTIONS` — e o mesmo `MANAGE_USERS` de identity). *(Nota 2026-09-13: a divergência real é na **escala**, não no staff — dentro do staff hr ≡ manager ([ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md)); na escala, hr **lê** nas unidades de que é membro e não gerencia ([ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md)).)* |
| **funcionário (employee)** | Papel fixo, tenant-scoped, com **permissões vazias** — na v1 **não enxerga nada de staff**; o único caso de uso futuro é consultar a própria escala (Step 4, fora deste subdomínio — roadmap 3.5 `non_goals`). Âncoras das permissões vazias: `Role.EMPLOYEE: frozenset()` em `src/restaurant_hub/features/identity/domain/value_objects/role.py` (Stage 2.1, merged); mapeamento bronze do kickoff ("hoje só consulta"). |
| **admin de plataforma** | Fora do tenant; bypass de visibilidade é da fundação (ADR 2.1.0001), sem particularidade de staff. |

> **Lacuna fechada (2026-10-21) —
> [ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md):** o **detalhe da
> divergência hr × manager** era lacuna aberta deste doc — lacuna fechada pela Stage 3.4, cujo concept
> perguntava se o RH veria o tenant inteiro ou só o cadastro, sem jornada. O **sponsor** decidiu em
> 2026-08-12 e **mudou o eixo** — a divergência não é de alcance, é de **família de operação**:
> *"RH pode mexer nos cadastros dos funcionários (cadastrar, desativar, editar etc). Apenas o
> gerente ou dono pode mexer na escala."* Jornada contratada, preferência de turno e
> indisponibilidade são **cadastro**, e o RH as edita. A matriz exata no staff:
>
> - `owner`, `manager` e `hr` detêm as **mesmas duas** permissões de staff: `MANAGE_STAFF` (os
>   registros de funcionário — **por unidade**: o dono em todas as do tenant, gerente e RH nas de
>   que são membros) e `MANAGE_JOB_FUNCTIONS` (o catálogo de funções — **do restaurante inteiro**,
>   sem unidade alvo, porque a função é do tenant, §3.2;
>   [ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md));
> - `employee` e `platform_admin` não detêm nenhuma;
> - o alcance cross-unidade do RH foi **explicitamente recusado** — era a opção recomendada pelo
>   concept, não a decisão.
>
> A frase que a linha RH trazia ("é NO STAFF que hr diverge do manager — visibilidade e permissões
> de equipe são o único eixo de divergência") registrava a previsão do kickoff #10. O que dela
> continua de pé é que a divergência existe; ela se materializa na escala, onde o RH **lê** e não
> gerencia ([ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md), que supera em
> parte o §3 do ADR 3.4.0006).

---

## 5. Evoluções previstas (não-escopo v1)

Registradas para que o modelo v1 não as bloqueie; **nenhuma entra sem revisão consciente** dos
documentos que as excluíram:

- **Recorrência de indisponibilidade** ("toda segunda de manhã") — evolução aditiva sobre o
  intervalo instante→instante. Overview §3; ADR 3.1.0001 (trade-off aceito).
- **Setor** como atributo (de função ou funcionário) — termo já ratificado no glossário
  (overview §9), sem feature que o exija na v1.
- **Papel-por-unidade** — o membership v1 é VO minimal sem papel por unidade (ADR 2.1.0001);
  refinamento futuro do RBAC.
- **Valor monetário do período extra** — a classificação "conta ou não para a carga" fica; dinheiro
  só entra com **revisão consciente do overview** (que hoje o exclui em §3 "Fora do escopo").
  Kickoff #11.

---

## 6. Registro das decisões do gate (2026-07-23)

Decisões tomadas no gate de domínio do Step 3, cada uma com sua âncora durável no repo:

**Com alternativa real descartada — registradas no
[ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md):**

- **(i)** Indisponibilidade em intervalos **data-hora** com semântica **semi-aberta** `[início, fim)`;
  dia inteiro é caso particular; adjacentes não conflitam (decisão do sponsor).
- **(ii)** **UMA** carga semanal contratada (horas) por funcionário de jornada fixa; o teto de horas é
  política de validação do scheduling (`max_hours_policy`, distinta de `workload_policy`).
- **(iii)** Cópia de funcionário entre unidades **não carrega** o vínculo `user_id`; vínculo é decisão
  explícita por registro (Stage 3.5).

**Derivações ancoradas (sem alternativa real — decididas pelos docs):**

- Fronteiras horárias dos períodos nomeados pertencem ao **scheduling** — roadmap 3.2 `non_goals`;
  roadmap, Stage 4.2.
- Função de trabalho com escopo de **tenant** — overview §3 ("customizável por restaurante").
- Atributos mínimos da função: nome verbatim único — ADR 2.3.0005; overview §3
  (parametrização é da demanda da escala). Ciclo de vida (ativo/inativo × remoção) era **lacuna fechada pela Stage 3.2**
  (§3.2), **em 2026-08-09**, pelo
  [ADR 3.2.0005](../../adr/3_2_0005-job-function-has-no-lifecycle-state.md): a função **não tem
  estado**, e a remoção guardada é o único caminho de saída.
- Recorrência de indisponibilidade **fora da v1** — overview §3 (períodos absolutos: férias/atestados).
- Interpretação temporal no **fuso da unidade** — overview §6. A **representação** foi fixada
  depois pelo [ADR 3.1.0005](../../adr/3_1_0005-naive-wall-clock-unavailability-datetimes.md)
  (2026-07-27): relógio de parede ingênuo, sem conversão no domínio do staff (§3.6).
- CLT entra **só como fronteira terminológica**; teoria de validação trabalhista é do gate do Step 4 —
  overview §9 e §6.
- Período extra = **classificação sem dinheiro** — kickoff #11; overview §3 "Fora do escopo".
- Backfill do doc de domínio de **identity** — issue #30, sem bloquear o Step 3.

---

## 7. Referências

### Âncoras internas (fontes ratificadas — passo 1 da barra de fontes)

- [`overview.md`](../../overview.md) — §3 Escopo (equipe, login opcional, cópia, indisponibilidade,
  fora-do-escopo), §6 Restrições (CLT não hard-coded; fuso por unidade), §9 Glossário (língua
  ubíqua), §10 Referências (fontes setoriais de terminologia).
- [`roadmap.md`](../../roadmap.md) — bloco "Step 3 — Equipe da unidade", Stages 3.1–3.8
  (contratos, DoD, non_goals); ROADMAP-1 (BCs); ROADMAP-3 (tenancy row-level).
- [`shift-scheduling.md`](../scheduling/shift-scheduling.md) — teoria do BC scheduling, que lê os
  dados do staff: desligamento reconciliado na leitura e "conta para a carga" na alocação (§3.4),
  indisponibilidade cruzada sem conversão (§3.6.6, §3.9) e exceção de função (§3.6.7).
- [ADR 0.0.0003](../../adr/0_0_0003-formalize-domain-and-audits-doc-categories.md) — contrato da
  categoria `domain/` que este doc instancia.
- [ADR 2.1.0001](../../adr/2_1_0001-identity-aggregates-and-membership.md) — agregados de
  identity, `UnitMembership`, eixos de visibilidade.
- [ADR 2.3.0005](../../adr/2_3_0005-names-persisted-verbatim.md) — dados livres persistidos
  verbatim (nome de função).
- [ADR 2.5.0002](../../adr/2_5_0002-dedicated-single-use-setup-token.md) — token de setup dedicado
  e de uso único.
- [ADR 2.5.0004](../../adr/2_5_0004-unusable-hash-for-pending-accounts.md) — `unusable_hash` para
  conta pendente.
- Decisões de kickoff ratificadas (memória do projeto, 2026-07-16/19): #5 (carga fixa =
  horas/semana + preferência), #6 (períodos nomeados), #10 (hr = variante; diverge no staff — eixo
  reenquadrado pelo sponsor para a escala, ADR 3.4.0006; ver §4), #11 (extra sem dinheiro),
  derivada (dois caminhos de login).
- [ADR 3.1.0001](../../adr/3_1_0001-workforce-gate-modeling-decisions.md) — as três decisões de
  modelagem com alternativa real do gate de domínio do Step 3 (2026-07-23); as demais decisões do
  gate são derivações ancoradas — ver §6.
- [ADR 3.1.0002](../../adr/3_1_0002-minimal-employee-record-attributes.md) — atributos cadastrais
  mínimos do registro: id opaco, nome verbatim não-vazio e não-único, sem contato na v1 (§3.1).
- [ADR 3.1.0004](../../adr/3_1_0004-shift-preference-scope-and-cardinality.md) — preferência de
  turno do registro, declarável pelos dois perfis, como conjunto não-vazio de períodos (§3.3, §3.5).
- [ADR 3.1.0005](../../adr/3_1_0005-naive-wall-clock-unavailability-datetimes.md) — instantes de
  indisponibilidade como relógio de parede ingênuo da unidade; conversão fora do domínio do staff
  (§3.6).
- [ADR 3.1.0006](../../adr/3_1_0006-employee-function-set-cardinality.md) — o registro referencia
  um conjunto não-vazio de funções (§3.1).
- [ADR 3.2.0003](../../adr/3_2_0003-copy-employee-full-duplication.md) — a cópia entre unidades
  duplica o registro inteiro, com lista de exclusão fechada (§3.7).
- [ADR 3.2.0005](../../adr/3_2_0005-job-function-has-no-lifecycle-state.md) — função de trabalho
  **sem** ciclo de vida; remoção guardada como único caminho de saída (§3.2). Supersede o
  [ADR 3.1.0003](../../adr/3_1_0003-job-function-lifecycle-soft-state.md) (`superseded`).
- [ADR 3.2.0006](../../adr/3_2_0006-employee-lifecycle-and-guarded-deletion.md) — ciclo de vida do
  **registro de funcionário**: estado ativo/inativo com desligamento e recontratação, mais remoção
  definitiva guardada (§3.1).
- [ADR 3.2.0007](../../adr/3_2_0007-terminated-employee-remains-editable.md) — o registro desligado
  permanece editável e nenhuma edição o reativa (§3.1).
- [ADR 3.4.0005](../../adr/3_4_0005-repeated-copy-remains-a-declared-limit.md) — a cópia repetida
  para o mesmo destino continua limite declarado, sem guarda de duplicidade (§3.7).
- [ADR 3.4.0006](../../adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md) — duas permissões
  de staff; dentro do staff hr ≡ manager, e a divergência é de família de operação (§4).
- [ADR 3.4.0008](../../adr/3_4_0008-tenant-wide-permissions-exempt-from-unit-scope.md) — a
  permissão do catálogo de funções é tenant-wide, sem unidade alvo (§4).
- [ADR 3.5.0001](../../adr/3_5_0001-cross-bc-facade-and-gateway-edge.md) — fachada de identity e
  gateway de staff, a única aresta entre os dois bounded contexts nomeada no contrato de import
  (§3.8).
- [ADR 3.5.0002](../../adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md) — conta
  pendente e link de definição de senha entregue em mãos, sem senha provisória (§3.8).
- [ADR 3.5.0003](../../adr/3_5_0003-termination-revokes-sessions-account-remains.md) — desligar
  revoga as sessões do login antes de gravar; a conta continua existindo; registro com login não é
  removido (§3.1, §3.8). O §1 (revogação incondicional) e metade do §5 foram superados pelo
  ADR 3.8.0001.
- [ADR 3.5.0004](../../adr/3_5_0004-user-id-as-nullable-opaque-column.md) — `user_id` como coluna
  anulável e opaca, que a cópia não carrega (§3.7, §3.8).
- [ADR 3.7.0001](../../adr/3_7_0001-every-staff-use-case-authorizes-its-own-target.md) — toda
  operação de staff autoriza o próprio alvo, qualquer que seja quem a chama; a cópia autoriza a
  unidade de origem e a de destino (§3.7). A matriz de papéis do §4 não muda.
- [ADR 3.8.0001](../../adr/3_8_0001-termination-revokes-only-access-the-record-grants.md) — o
  desligamento revoga as sessões só quando o registro é a fonte do acesso (registro ativo, único
  ativo do login na unidade, login de papel `employee`) e nunca desativa a conta; supersede em parte
  o ADR 3.5.0003 (§3.8).
- [ADR 4.1.0003](../../adr/4_1_0003-v1-validation-policy-set-defaults-and-modes.md) — "conta para a
  carga" é atributo da alocação, lido só pela política de carga (§3.3).
- [ADR 4.1.0004](../../adr/4_1_0004-hr-reads-schedules-in-member-units.md) — o RH lê a escala nas
  unidades de que é membro e não a gerencia (§4).
- [ADR 4.1.0005](../../adr/4_1_0005-unit-timezone-owned-by-identity.md) — o fuso da unidade pertence
  ao `Unit` de identity (§3.6).
- [ADR 4.1.0006](../../adr/4_1_0006-termination-reconciled-on-read-and-guarded-delete-by-reverse-port.md)
  — desligamento reconciliado na leitura pelo scheduling; guarda de remoção por port reverso (§3.1).

### Fontes primárias — legislação trabalhista (fronteira terminológica, §3.4)

> BRASIL. **Decreto-Lei nº 5.452, de 1º de maio de 1943** (Consolidação das Leis do Trabalho),
> arts. 443, *caput* e § 3º, e 452-A, com redação dada pela **Lei nº 13.467, de 13 de julho de 2017**
> (Reforma Trabalhista). Texto consolidado. Brasília: Presidência da República. Disponível em:
> https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm. Acesso em: 23 jul. 2026.
>
> BRASIL. **Lei nº 13.467, de 13 de julho de 2017**. Altera a Consolidação das Leis do Trabalho
> (CLT). Disponível em: https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2017/lei/l13467.htm.
> Acesso em: 23 jul. 2026.
>
> (Nota: a MP nº 808/2017, que alterava temporariamente o art. 452-A e criava os arts. 452-B a
> 452-H, teve vigência encerrada em 23/04/2018 — Ato Declaratório CN nº 22/2018 — e não integra o
> direito vigente.)

### Fontes setoriais (sustentam terminologia, não regra — overview §10)

Factorial HR, Shifton, Goomer, EPOC, GastronoMundo, Saipos, tio.digital, Fecomercio — listadas em
[`overview.md`](../../overview.md) §10 (pesquisa de terminologia, jul/2026).
