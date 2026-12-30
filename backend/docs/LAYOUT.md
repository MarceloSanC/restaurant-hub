# LAYOUT.md — Convenções de Arquitetura

Este documento é a fonte da verdade sobre como o código está organizado e quais regras de
dependência devem ser seguidas. **Leia antes de criar qualquer arquivo.**

---

## 1. Visão Geral

A arquitetura combina dois padrões complementares:

**Vertical Slices (Feature-based):** cada funcionalidade de negócio vive em seu próprio
diretório (`features/<feature>/`), contendo todas as camadas necessárias — desde a entidade
de domínio até o controller HTTP. Isso maximiza a coesão: tudo relacionado a um bounded
context fica em `features/<feature>/`.

**Ports & Adapters (Hexagonal) dentro de cada slice:** o interior de cada feature é dividido
em camadas com regras rígidas de dependência. O domínio não sabe nada sobre o mundo externo;
a aplicação orquestra via interfaces (ports); os adapters conectam ao mundo real.

**Shared (Preocupações Transversais):** código genuinamente reutilizável entre features fica
em `shared/`. Tudo que é específico de uma feature fica na feature.

---

## 2. Estrutura de Pastas

```
src/restaurant_hub/
├── main.py                         # Entrypoint ASGI
├── cli.py                          # Entrypoint dos comandos sem usuário (ADR 10.4.0001)
├── composition_root.py             # Ponto de montagem — a ordem dos módulos e o que um lê do outro
├── composition/                    # A montagem de cada módulo: common.py e um <feature>.py por feature (§6)
│
├── features/                       # Um diretório por bounded context / vertical slice
│   └── <feature>/                  # Placeholder: cada feature do seu projeto
│       ├── domain/                 # Núcleo — zero dependências externas
│       │   ├── entities/           # Objetos com identidade
│       │   ├── value_objects/      # Objetos imutáveis sem identidade
│       │   ├── services/           # Serviços de domínio (lógica que não cabe em entidade)
│       │   └── exceptions/         # Exceções de domínio
│       │
│       ├── application/            # Orquestração — depende apenas de domain + ports
│       │   ├── use_cases/          # Um arquivo por use case (create_order.py, cancel_order.py) — são os ports primários
│       │   ├── dtos/               # Objetos de transferência (commands, queries, results)
│       │   ├── facade.py           # (opcional) Open Host Service: o único módulo deste BC importável por outro BC (§3)
│       │   └── ports/              # Interfaces (Protocols Python)
│       │       └── out/            # Ports secundários / driven
│       │
│       └── adapters/               # Implementações concretas dos ports
│           ├── inbound/            # Adapters primários (HTTP, CLI, workers)
│           │   ├── http/           # Router FastAPI, schemas Pydantic de request/response
│           │   └── cli/            # (opcional) O trabalho de um comando, em partes independentes
│           └── out/                # Adapters secundários (banco, email, APIs externas)
│               ├── postgres/       # Repositório SQLAlchemy, mappers
│               └── identity/       # Gateway para outro BC: implementa um port daqui sobre a fachada de lá (§3)
│
└── shared/                         # Código transversal — usado por múltiplas features
    ├── domain/                     # Raiz das violações de regra de negócio (DomainError)
    ├── application/                # Ports compartilhados (Clock, IdGenerator, RequestLimiter), ApplicationError
    │                               # e network_origin (o endereço que as rotas sem login contam)
    └── infrastructure/             # Implementações de infraestrutura
        ├── config/                 # Settings (pydantic-settings)
        ├── database/               # Engine SQLAlchemy, sessões
        ├── http/                   # FastAPI app factory, middlewares, error handlers
        ├── logging/                # Configuração de logging estruturado
        ├── clock/                  # SystemClock (implementa shared Clock port)
        ├── limits/                 # InMemoryRequestLimiter (implementa shared RequestLimiter port)
        └── uuid_generator/         # Uuid4Generator (implementa shared IdGenerator port)

tests/
├── unit/                           # Testes sem I/O — rápidos, sem fixtures de banco
│   ├── features/<feature>/
│   │   ├── domain/                 # Testam entidades, value objects, serviços
│   │   ├── application/            # Testam use cases com fakes
│   │   └── adapters/               # Parte do adapter testável SEM I/O (schema declarado, mappers puros, wiring)
│   ├── shared/                     # tests/unit/shared/ — kernel compartilhado (espelha src/restaurant_hub/shared/)
│   └── test_bootstrap.py           # Testa composition_root + entrypoint main (sem feature)
├── integration/                    # Testam adapters reais contra banco/serviços
│   └── features/<feature>/adapters/out/postgres/
├── contract/                       # Validam que fake e implementação real respeitam o contrato
│   └── features/<feature>/
├── e2e/                            # Sobem a app completa via HTTP
│   ├── features/<feature>/
│   └── test_app_smoke.py           # Smoke da app factory (middlewares + error handlers, sem feature)
└── fakes/                          # Implementações fake dos ports para uso em testes
    ├── shared/                     # Fakes dos ports compartilhados (Clock, IdGenerator)
    └── features/<feature>/
        └── in_memory_<entity>_repository.py

migrations/
├── alembic.ini
├── env.py
└── versions/                       # Arquivos gerados pelo alembic revision
```

---

## 3. Camadas e Regras de Dependência

A regra fundamental: **as dependências apontam para dentro** (em direção ao domínio),
nunca para fora.

```
adapters  →  application  →  domain
               ↑
           shared/application/ports
               ↑
           shared/infrastructure  (apenas via montagem, §6)
```

### Domain

- **Pode importar de:** apenas stdlib Python e outros módulos dentro de `domain/`
- **Nunca pode importar de:** `application/`, `adapters/`, `shared/infrastructure/`, FastAPI, SQLAlchemy
- **Contém:** entidades, value objects, serviços de domínio, exceções de domínio

### Application

- **Pode importar de:** `domain/`, `shared/domain/`, `shared/application/ports/`,
  `shared/application/errors.py` (desde a Stage 3.9 — a raiz `ApplicationError`)
- **Nunca pode importar de:** `adapters/`, `shared/infrastructure/`
- **Contém:** use cases, DTOs (commands, queries, results), ports (Protocols) e, em
  `errors.py`, a raiz de aplicação do BC

**Duas raízes de erro, uma por significado** ([ADR 3.9.0001](./adr/3_9_0001-error-roots-by-meaning-status-by-map.md)).
Erro que nomeia regra de negócio descende da raiz de domínio do BC (`DomainError`); falha
de caso de uso que não é regra — recurso endereçado inexistente, credencial que não
autentica, identificador técnico que colide, pedido ou insumo malformado — descende da raiz
de aplicação do BC (`ApplicationError`). Cada classe tem **uma** base. O status HTTP sai
**só** do mapa do adapter de entrada do BC; a hierarquia não é ordenada para o framework, e
a regra 11 de `scripts/check_layout.py` reprova vocabulário de protocolo nos módulos de
exceção.

### Adapters

- **Pode importar de:** `application/` (ports e DTOs), `domain/` (entidades para mappers)
- **Nunca pode importar de:** outros adapters da mesma feature (exceto via port)
- **Contém:** implementações concretas dos ports (repositórios, controllers HTTP)

### Travessia entre bounded contexts (desde a Stage 3.5)

Bounded contexts são **independentes** (contrato `bc-independence` do import-linter):
nenhum módulo de `features/<a>/` importa `features/<b>/`. A única exceção tem forma fixa
([ADR 3.5.0001](./adr/3_5_0001-cross-bc-facade-and-gateway-edge.md)):

- o BC **fornecedor** expõe um *Open Host Service* in-process em
  `features/<b>/application/facade.py` — assinaturas em **primitivos**, conversão para
  value objects por dentro, exceções próprias **sem tradução**, re-exportando as que o
  consumidor precisa capturar; a fachada **não autoriza as próprias operações** (pode
  **expor** uma decisão de acesso, como a `IdentityAccessFacade` — ADR 0.0.0016);
- o BC **consumidor** implementa o seu port-out num **gateway** em
  `features/<a>/adapters/out/<b>/`, que importa **só** `features.<b>.application.facade`
  e traduz as exceções para o vocabulário do próprio BC;
- a aresta é **nomeada** no `.importlinter`, um par por travessia
  (`features.<a>.adapters.out.<b>.* -> features.<b>.application.facade`, com
  `unmatched_ignore_imports_alerting = error`), e um teste assere a **lista exata** — uma
  segunda aresta entra por decisão, nunca por deriva.

**Os use cases que só a fachada chama não autorizam** ([ADR 0.0.0020](./adr/0_0_0020-identity-use-cases-authorize-their-own-target.md)):
quem autoriza é o consumidor da fachada, então um terceiro importador reabriria a decisão.
O alcance deles — só `features.identity.application.facade` e `composition/identity.py` os
importam — é guardado pelo teste CA14 (`test_use_cases_authorize.py`, que varre `src/` por
AST, inclusive import por string) e repetido na parte estática pelo contrato
`identity-facade-only-reach` do import-linter (`type = protected`, issue #246). A lista de
módulos do contrato é a de `_FACADE_ONLY` do CA14, e um teste trava a igualdade: use case
facade-only novo entra nas duas no mesmo commit.

**O tradutor de acesso também é um adapter da aresta** (issue #47, [ADR 0.0.0016](./adr/0_0_0016-staff-access-guard-is-an-adapter-over-an-identity-access-facade.md),
que supera o ADR 3.4.0001 §3 e fecha o ADR 3.5.0001 §5): o `AccessGuard` de staff é
`features/staff/adapters/out/identity/local_access_guard.py`. Ele **autoriza** pela fachada
de acesso de identity e **autentica** por um chamável que a montagem (§6) liga ao
adapter de entrada de identity (`IdentityGuard.authenticate_principal`), cujo tipo de retorno
é o publicado pela fachada — o que é HTTP (extrair o Bearer, anotar o ator para o log) fica
numa cópia só, do lado de identity. Quando o que um BC precisa de outro tem uma metade que é
do adapter de entrada do fornecedor, a forma é essa: a metade de aplicação pela fachada, a
outra **injetada** pelo composition root, nunca importada.

### Shared

- `shared/domain/` — mesmas regras de `domain/`
- `shared/application/` — mesmas regras de `application/`
- `shared/infrastructure/` — pode usar qualquer lib externa; é instanciado na montagem (§6)

> **Trocar uma dependência operacional** (provedor LLM, banco, scheduler)
> sem quebrar o port nem perder o rastro de decisão: ver
> [`operational-evolution-policy.md`](./operational-evolution-policy.md)
> (3 invariantes de neutralidade do port + ADR com `supersedes`).

---

## 4. Features vs Shared

**Coloque em `features/<nome>/`** quando:
- A lógica é específica de um bounded context (ex: cálculo de desconto de pedidos)
- A entidade tem identidade própria naquele contexto (ex: `Payment`, `Customer`)
- O port é consumido apenas por aquela feature

**Coloque em `shared/`** quando:
- É genuinamente reutilizado por 2+ features (ex: `Clock`, `IdGenerator`, `EmailSender`)
- É infraestrutura cross-cutting (ex: configuração, logging, factory do FastAPI)
- É uma abstração agnóstica de feature (ex: `DomainError`, `ApplicationError`)

**Regra prática:** em caso de dúvida, comece na feature. Mova para shared apenas quando
a segunda feature precisar do mesmo código.

**E "reutilizado" é medido, não previsto.** `Pagination` e `ApplicationError`
entraram aqui pelo template e passaram seis Stages sem um único consumidor —
`Pagination` levantando `ValueError` cru, que não é `DomainError` e, alcançado
pelo HTTP, produziria 500. Os dois foram removidos na issue #45, e
`scripts/check_dead_shared.py` (alvo `layout-check`) reprova o nome público de
`shared/domain/` ou `shared/application/` que não tem uso em `src/`. Promoção
para `shared/` sem consumidor não é abstração prematura só em teoria: é código
que ninguém exercita, num pacote que todas as features leem.

> **Nota (2026-11-02, Stage 3.9):** `ApplicationError` voltou, agora em
> `shared/application/errors.py`, com o consumidor medido antes da promoção: a raiz de
> aplicação de cada um dos três BCs (ADR 3.9.0001). Na mesma Stage saiu
> `NotFoundError`, que ficara sem subclasse quando os erros de "não encontrado" deixaram
> a herança dupla.

---

## 5. Portas (Ports)

Ports são interfaces Python (`Protocol`) que definem contratos entre camadas.

### Ports Primários / Driving — são as classes de use case

São acionados por atores externos (HTTP, CLI, mensageria) e definem o que a aplicação
**aceita** como entrada. **Não há `ports/in/`**: o port primário deste projeto é a
própria classe de use case, com o seu `execute(<Command>) -> <Result>`. O adapter de
entrada recebe a instância por injeção (`Depends`) e a chama.

Um `Protocol` separado por use case seria uma interface com exatamente uma
implementação, escrita por nós, para desacoplar código nosso de código nosso — e
nenhum consumidor a usaria como ponto de variação. O que precisa ser abstrato é o que
o use case **consome**, e isso são os ports de saída. Ver **ADR 0.0.0006**.

### Ports Secundários / Driven (`ports/out/`)

São implementados por adapters externos. Definem o que a aplicação **precisa** do mundo
externo. O use case depende da interface, não da implementação concreta.

Exemplo: `<Entity>Repository` — contrato que o use case usa para persistir uma entidade.

---

### A fronteira transacional (desde a Stage 2.6)

Use case que escreve **mais de uma vez** numa requisição escreve dentro de uma
**unidade de trabalho** — um port de saída como os outros, injetado pelo
composition root ([ADR 2.6.0001](./adr/2_6_0001-identity-unit-of-work-port-and-ambient-connection.md),
[ADR 2.6.0002](./adr/2_6_0002-unit-of-work-scope-identity-only-no-cross-bc-transaction.md)):

- **Quem abre a unidade é o use case**, com `with self._unit_of_work.transaction():`
  em volta **só** das escritas que precisam ser atômicas. Leitura e checagem que
  decidem se haverá escrita vêm antes; trabalho de CPU caro (o hash argon2 da
  senha) vem antes; efeito colateral que não se desfaz (e-mail) vem **depois** do
  commit. Escrita que precisa comitar mesmo quando o use case recusa (a revogação
  em massa do reuso de refresh) fica fora, seguida do `raise`.
- **A unidade é de um bounded context e não atravessa a fachada.** Hoje só
  identity tem uma (`features/identity/application/ports/out/unit_of_work.py`);
  staff escreve uma vez por requisição em staff, e as travessias staff → identity
  seguem ordenadas, com as janelas declaradas (ADR 4.1.0006 Alt. A). O port fica
  na feature até um segundo BC precisar dele (§4).
- **O adapter não muda o construtor dos repositórios**: eles pedem a conexão a
  `unit_connection` e recebem a da unidade ativa do **mesmo** engine, num
  savepoint por chamada — por isso repositório e unidade precisam do mesmo
  `Engine` no composition root.
- **`scripts/check_layout.py` regra 10** reprova o use case com duas ou mais
  escritas que não estejam todas dentro de **um** bloco de unidade (escrita em
  laço conta duas; só o "grava e recusa" é tolerado fora). Exceções vivem numa
  allowlist contável, como a do charter (regra 6) — hoje, as travessias de staff
  para identity (ADR 2.6.0002, nota da Stage 3.10). A chamada a uma função de
  módulo de `use_cases/` que grava por um parâmetro anotado com o port (ou chama
  outra que grava) conta como escrita do use case: a lista desses auxiliares é
  **derivada** do código (`helper_writes`, issue #243), não escrita à mão. O
  método de repositório se classifica pelo nome; todo **outro** port de saída
  (de feature ou de `shared/`) precisa estar classificado no script — em
  `GATEWAY_WRITE_METHODS`, com os métodos que gravam, ou em `NON_WRITING_PORTS`,
  com o motivo de não gravar — ou a regra reprova (issue #260, nota do
  ADR 2.6.0002).

## 6. Composition Root

`composition_root.py` é o **ponto de montagem** da aplicação, e a montagem de cada módulo mora em
`composition/<módulo>.py` ([ADR 0.0.0042](./adr/0_0_0042-each-bounded-context-is-wired-in-its-own-file.md)):

| Arquivo | O que faz | O que importa |
|---|---|---|
| `composition/common.py` | monta uma vez o que todos dividem (`Common`: configuração, engine, clock, id generator, e-mail) | `shared/` e fachadas |
| `composition/<módulo>.py` | instancia os adapters e os use cases do módulo e as fachadas que ele oferece (`wire_<módulo>`), liga as rotas (`wire_<módulo>_http`) e, se houver, o trabalho agendado (`wire_<módulo>_command`) e a fachada que diz a staff o que está em uso (`wire_<módulo>_usage`, montada antes dele; [ADR 0.0.0043](./adr/0_0_0043-a-staff-record-that-another-module-cites-is-not-deleted.md)) | o próprio módulo, `common.py` e a `application/facade.py` dos outros |
| `composition_root.py` | chama os módulos na ordem, passa a um a fachada do outro e devolve o contêiner agrupado por módulo (`deps.staff.create_employee`) | `composition/`; feature nenhuma |

**Módulo novo:** um arquivo em `composition/` e, no `composition_root.py`, o campo em
`ApplicationDependencies`, a chamada em `wire_dependencies` e a linha em `build_http_wiring`, no fim dos
blocos: a ordem deles é a das rotas no OpenAPI publicado.

**Quem confere.** Fora da montagem, o import-linter: só `composition` importa `features.*.adapters`
(`adapters-wired-by-composition`), e só o `composition_root` importa `composition`
(`composition-only-by-root`). Dentro dela, a regra 6 do `check_layout.py`: cada arquivo só importa o que a
tabela diz, e toda feature tem o seu.

**O charter, como regra mecânica (issue #45, `check_layout.py` regra 6).** Esses
arquivos só podem conter classes `@dataclass` (os contêineres), as funções de
wiring — as da tabela e, no ponto de montagem, `wire_dependencies`, `build_http_wiring` e
`wire_command_dependencies` — e **nenhum `raise`**: quem
monta o grafo não recusa pedido. As allowlists **contáveis** do script estão
**vazias** desde a issue #47, que moveu para `staff/adapters/out/identity/` a única
exceção que já tiveram (`_IdentityAccessGuard` e o seu helper `_tenant_id_do_ator`);
entrada nova reprova até ser justificada citando a issue que a remove, e entrada
que já não corresponde a nada em `src/` reprova também.

**O contêiner expõe use cases, não repositórios, e a exceção provisória acabou (Stage 4.5).** De 2026-11-16 (Stage 4.4) até a 4.5, o
contêiner `ApplicationDependencies` expôs, além de use cases, três **ports de dados** de
scheduling — `scheduling_schedules`, `scheduling_settings` e `scheduling_staff_read` —, porque os
sete use cases do BC exigiam o `AccessGuard` de scheduling, que ainda não existia (concept 4.4 §7
D-WIRING). A Stage 4.5 montou os sete use cases e o guard e removeu os três campos;
`tests/unit/features/scheduling/adapters/test_composition_root_scheduling.py` trava que o
contêiner tem os use cases e o guard, e nenhum port de dados de scheduling.

**Por que isso importa:**
- Mantém o domínio e a application totalmente desacoplados de implementações concretas
- Facilita trocar uma implementação (ex: Postgres → DynamoDB) sem tocar em nenhuma regra de negócio
- Torna explícitas, num arquivo só, a ordem de montagem e as leituras entre módulos

```python
# composition_root.py — exemplo de uso
deps = wire_dependencies()
app.dependency_overrides[get_create_order_use_case] = lambda: deps.orders.create_order
```

**Fronteira aceita — `shared/infrastructure` ↔ `composition_root`.** O arquivo
`shared/infrastructure/http/app.py` (factory do FastAPI) importa
`composition_root`, que por sua vez importa a montagem de cada módulo, e ela, os
adapters. Isso parece quebrar a regra "shared não importa de features", mas é
exceção declarada: composition_root é o **único** ponto onde o caminho indireto
`shared → composition_root → composition → features.adapters` é permitido. O
`scripts/check_layout.py` não detecta esse caminho indireto (limitação
documentada no script) — depende de revisão manual no gate de saída da Stage.

---

## 7. Regras de Ouro

- **Domain tem zero I/O.** Nenhuma entidade ou value object chama banco, rede ou arquivo.
- **Use cases retornam DTOs, não entidades.** Entidades de domínio (com identidade, mutáveis) não vazam para fora da camada application. **Value objects** imutáveis de domínio (ex: `Money`) **podem** trafegar em DTOs — são valores puros sem identidade, indistinguíveis de tipos primitivos do ponto de vista do consumidor.
- **Um use case por arquivo.** `create_order.py`, não `order_use_cases.py`.
- **Adapters implementam ports.** `PostgresPaymentRepository` satisfaz `PaymentRepository` Protocol.
- **Fakes implementam os mesmos ports.** `InMemoryPaymentRepository` satisfaz `PaymentRepository` Protocol.
- **Testes unitários usam fakes.** Nenhum teste unitário toca banco ou rede.
- **Tests de contrato validam a equivalência.** A fake e a implementação real devem passar nos mesmos testes.
- **O tenant que decide acesso vem do token.** Um tenant na requisição é declaração **confirmada contra** ele, nunca a fonte; só aparece no path quando o BC é dono do tenant como recurso endereçável, ou o ator pode agir fora do próprio tenant. Texto normativo (três cláusulas), fontes e gatilho de reabertura: [ADR 0.0.0005](./adr/0_0_0005-tenant-comes-from-the-token-unless-it-is-the-resource.md).
- **Imports sempre absolutos.** Nunca `from ..domain import` — use o caminho completo.
- **Nenhum import circular.** Se você precisar, é sinal de que a camada está errada.
- **Shared não importa de features.** O fluxo é sempre: features → shared, nunca o contrário.

