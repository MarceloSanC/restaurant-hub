---
title: Technical — Stage 1.1 — SPA v1
description: Tasks e commits, como a Stage foi executada em paralelo, gates medidos, decisões das sessões, simplificações do mock e o que não foi verificado
when-use: Para auditar a Stage 1.1 ou retomar a partir dela
status: done
stage_id: 1.1-spa-v1
issue_id: 1
created_at: 2026-11-16
updated_at: 2026-12-02
---

# Technical — Stage 1.1 — SPA v1

Concept: [`concept.md`](concept.md) · levantamento: [`survey.md`](survey.md), [`survey-backend.md`](survey-backend.md).

## 1. Execução

A fundação (Tasks 01–10) foi escrita em sequência pela sessão orquestradora. As telas foram escritas por
**cinco sessões em paralelo**, cada uma na própria worktree saindo de `feat/1-1-1-spa-v1`, com pastas
disjuntas (arquivos compartilhados: só arquivos novos; nenhuma sessão editou `app/` alheio). A
orquestradora triou as decisões (protocolo `evidence-resolution`), integrou por merge `--no-ff` e
corrigiu o que as sessões apontaram na fundação.

| Frente | Branch | Tasks |
|---|---|---|
| fundação (orquestradora) | `feat/1-1-1-spa-v1` | 01–10, 31–32 |
| equipe | `feat/1-1-1-spa-v1-staff` | 11–12 |
| escala | `feat/1-1-1-spa-v1-scheduling` | 13–17 |
| admin e configurações | `feat/1-1-1-spa-v1-admin` | 18–22 |
| painéis | `feat/1-1-1-spa-v1-insights` | 23–26 |
| testes da fundação | `feat/1-1-1-spa-v1-foundation-tests` | 27–30 (interrompida pelo sponsor; concluída pela orquestradora) |

Único conflito de merge: dois `SettingsLayout.test.tsx` criados por frentes diferentes — mantidos os dois
(o segundo como `SettingsLayout.permissions.test.tsx`).

## 2. Tasks

| Task | Entrega | Commits |
|---|---|---|
| 01 | Vite + TS strict, ESLint com fronteiras de camada, Vitest, docs base | 1 + 1 fix (gate de cobertura → 90%) |
| 02 | cliente HTTP, erros, transporte, tipos reais (gerados) e previstos | 1 |
| 03 | tokens, aparência customizável, primitivas Radix | 1 + 4 fix |
| 04 | entities: sessão (refresh single-flight), workspace, staff, escala, módulos | 1 |
| 05 | servidor mock: núcleo, identity, staff, sementes | 1 + 1 fix |
| 06 | shell, navegação derivada, roteador | 1 + 1 fix |
| 07 | login, esqueci a senha, definir senha | 1 |
| 08 | skills públicas fixadas e adaptadas | 1 |
| 09 | esqueleto das páginas + handler de configuração de escala | 1 |
| 10 | scripts de worktree | 1 |
| 11 | funções de trabalho (+ habilitação por unidade em prévia) | 3 |
| 12 | funcionários: lista, cadastro, ficha (cadastro, indisponibilidades, acesso, ciclo de vida) | 3 |
| 13 | mock de escala: 11 operações, 9 políticas, projeção, auto-preenchimento | 1 |
| 14 | escalas: lista, leitura, impressão | 1 |
| 15 | editor com lote pendente, avaliação ao vivo, aceite de avisos, publicar, auto-preenchimento | 1 |
| 16 | calendário dia/semana/mês | 1 |
| 17 | minha escala | 1 |
| 18 | plataforma: provisionar, convidar dono, listar, corrigir e-mail | 1 |
| 19 | restaurante e unidades (com diretório local no modo live) | 1 |
| 20 | usuários e acessos | 1 + 1 fix |
| 21 | configuração de escala e validações | 1 + 1 fix |
| 22 | módulos, aparência, minha conta, sistema | 1 + 1 fix |
| 23 | ponto: mock, previsto × realizado, tolerâncias | 1 + 1 fix |
| 24 | hub: mock, painéis, Unidade Geral | 1 |
| 25 | páginas dos módulos | 1 |
| 26 | início por papel | 1 + 1 fix |
| 27–30 | testes da fundação e consertos achados por eles | 18 test + 12 fix/docs |
| 31 | levantamento, concept, ADRs, roadmap, pedidos ao backend | 2 |
| 32 | CI | 1 |

Totais: 76 commits sem contar os merges (75 de código e docs + este documento).

## 3. Gates (medidos em 2026-11-22, `npm run check`, exit 0)

| Gate | Resultado |
|---|---|
| typecheck (`tsc -b`, strict) | verde |
| lint (inclui as fronteiras de camada) | verde |
| testes | 91 arquivos, **1.722 testes** |
| cobertura (piso 90% em todas) | linhas **98,72%** · statements 98,19% · ramos 93,82% · funções 97,44% |
| build | verde; o mock sai em chunk próprio, carregado só com `VITE_USE_MOCK=true` |
| tipos gerados × snapshot | `gen:api:snapshot` reproduz o arquivo sem diff |

### Verificação em navegador real

Chrome 1360 px e 390 px, via `puppeteer-core` (fora do repositório), servidor de desenvolvimento no modo
demonstração. 34 combinações de tela × papel × largura (dono, funcionária, admin) + hub e editor no
tema escuro. Resultado final: **0 erros de console, 0 rolagem horizontal**. O passeio achou 2 defeitos,
corrigidos no commit `fix(shared.ui): tabela e selo de cabeçalho…`: (1) rótulos `sr-only` das tabelas
alargavam a página no celular (42–124 px); (2) o selo de prévia esticava na largura toda.

### Paleta de gráficos

Medida com `validate_palette.js` da skill `dataviz`: a paleta original **reprovava** (croma abaixo do piso,
separação para daltonismo na faixa de aviso). Trocada pelos 6 primeiros slots da paleta de referência,
que passa nos dois temas sobre as superfícies do projeto (resultado no comentário dos tokens em `src/index.css`).

## 4. Decisões

As da fundação estão nos ADRs 0.0.0001–0.0.0007. Abaixo, as tomadas na execução. P = preferência de
produto decidida pela opção recomendada (delegação do sponsor na orquestração), reversível.

### Corrigidas por evidência durante a Stage

```
[decision:E] password-policy — política de senha do cliente
Escolha: 12–128 caracteres, sem regra de composição (era 8 + letra e número)
Base: OWASP ASVS 4.0.3 V2.1.1, V2.1.2, V2.1.9 — texto bruto da tag v4.0.3 · ADR 0.0.0002
Verificado: sustenta
```
```
[decision:E] version-bump — a versão da escala sobe por lote ou por operação?
Escolha: +1 por operação efetiva, uma entrada de trilha por lote (o brief da orquestradora dizia "por lote" — estava errado)
Base: backend `scheduling/domain/entities/schedule.py` (cada mutação devolve `version + 1`); ADR 4.3.0001 "still raises the version twice and writes one entry"
Verificado: sustenta — conferido nas duas fontes
```
```
[decision:E] auth-port-timing — quando a porta de auth do cliente é configurada?
Escolha: useLayoutEffect (antes das consultas dos filhos)
Base: efeitos passivos rodam de filho para pai; com useEffect a primeira consulta após recarregar saía sem token. Teste: `SessionProvider.test.tsx` › "a porta de auth fica pronta ANTES das consultas dos filhos"
```

### Equipe
- `[decision:C]` funções oferecidas no formulário de funcionário: as da unidade (3.11) com recuo ao catálogo inteiro quando `not_available` — catálogo D.3.
- `[decision:E]` após 500 na criação de login, a tela só afirma "o login existe" depois de reler a unidade e ver o `user_id`.
- `[decision:C]` editar a habilitação de uma função: dono sempre; gerente/RH só sem "todas as unidades" e com todas as unidades visíveis.
- `[decision:P]` nomes com trim antes de enviar · carga semanal sem valor pré-preenchido · apagar registro com login é permitido tentar (o 409 explica "desligue") · link de acesso exibido uma vez, sem QR (exigiria dependência nova).

> **Revisar:** o trim de nomes contraria a regra do backend de guardar nomes *verbatim* (ADR 2.3.0005 e
> `workforce.md` "sem normalização silenciosa"). É normalização **no cliente**, não no servidor — mas
> muda o que é gravado. Mantido por ser reversível em `employees/schemas.ts` e `job-functions/schemas.ts`.

### Escala
- `[decision:C]` bloqueio e aviso não aceito na publicação: 409 com `violations` (catálogo C.6 "409 ou 422").
- `[decision:C]` "minha escala" compõe só unidades visíveis e registros ativos vinculados.
- `[decision:C]` períodos nomeados no auto-preenchimento: manhã 05–12, tarde 12–18, noite 18–24, madrugada 00–05 pelo início do turno (o backend declara o mapa como lacuna).
- `[decision:P]` auto-preenchimento exige lote limpo · mudança recusada volta ao último estado aceito com "Desfazer" · aceite vale só para o observado/limite exibidos.

### Admin e configurações
- `[decision:C]` restaurantes provisionados nesta sessão (modo live): `sessionStorage` — guarda e-mail de dono, menor exposição (degrau 2).
- `[decision:C]` gerente/RH não editam nem desativam usuário com unidade fora do seu alcance (fail-closed).
- `[decision:P]` papel do novo usuário sem pré-seleção · formulário único "convidar (recomendado) / criar com senha" · no modo live aceita id de unidade digitado · "Restaurar padrões" só nas validações · restaurar a demo encerra a sessão.

### Painéis
- `[decision:C]` quem sincroniza o ponto: quem lê (dono, gerente, RH); tolerâncias só o dono.
- `[decision:C]` turno sem marcação: falta só se terminou antes da última sincronização; senão pendente.
- `[decision:C]` hub numa rota só (`/hub/overview`), teto de 42 dias; vaga preenchida = min(quantidade, alocações ativas).
- `[decision:P]` pontualidade sobre turnos já apurados · escopo inicial = unidade em foco · gráficos com moldura própria (sem `ResponsiveContainer`).

## 5. Simplificações conhecidas do mock

- **Escala**: alocação de registro apagado é escondida (o backend falha fechado com `MissingStaffRecordsError`);
  `observed`/`limit` como inteiros em texto; adjacência entre escalas vizinhas não é revalidada;
  auto-preenchimento é heurística, não o domínio da Stage 5.1.
- **Ponto e hub**: horários ingênuos tratados no fuso do navegador; o fuso da unidade é ignorado.
- **Habilitação por unidade (3.11)**: o mock não impõe a regra ao criar/atribuir/copiar funcionário.
- Rota `GET …/schedules/{id}/changes` existe só no mock (pedido #16 ao backend).

## 6. Não verificado

- Contra o **backend real** (modo live): só por testes com o modo simulado; nenhuma chamada real feita.
- **Impressão** (escala, cartão de acesso): CSS de impressão não foi exercitado.
- **Leitor de tela e navegação só por teclado** em navegador: cobertos por testes de papel acessível em
  jsdom, não por auditoria manual.
- **Tooltips dos gráficos e tema escuro** fora do hub e do editor.
- Dois testes de `SchedulesPage` pulam entre 00:00 e 05:00 de segunda (semente usa o dia civil; a tela, o operacional).

## 7. Desvios do processo

- **Commits em `develop` local do frontend** para as Tasks 01–10: o hook `git_guard` do harness do backend
  recusa `checkout -b` e `worktree add` em qualquer checkout principal, e o script que ele indica é do backend.
  Criado `scripts/worktree-new.mjs` (Task 10); dali em diante tudo em worktree.
- **Sem remoto, issue e PR** durante a execução: o repositório existia só localmente. O sponsor publicou o
  repositório depois; a Stage chegou ao `develop` pelo PR #1.
- Commits `-fix` dentro da própria Stage, em vez de amend, para preservar a trilha de correção.

## 8. Auditoria (2026-12-02)

Auditoria de contexto limpo, método `stage-audit` do backend adaptado. Veredito: **aprovada**, sem bloqueante.

```
[measurement] gate local — `npm ci && npm run check` em f85918e: exit 0; 91 arquivos, 1.722 testes, 0 pulados;
  cobertura statements 98,19% · ramos 93,85% · funções 97,44% · linhas 98,72%; `gen:api:snapshot` sem diff.
  CI `ci` verde no run 46800476937.
[measurement] cobertura do inventário — 42/42 fluxos do survey-backend §E com rota/tela (`app/router.tsx`,
  `app/settings-sections.tsx`); 27/27 operações do snapshot chamadas por `apiFetch` sem `planned`
  (entities/session, entities/staff, entities/workspace, features/platform, features/users).
[finding] deriva do contrato — o backend `develop@0fec6519` tem 32 operações (snapshot: 27): 3.10
  (`…/login-link`), 3.11 (`/units/{u}/job-functions`, `/job-functions/{id}/units`), `timezone` em unidade, e
  `POST /job-functions` sem `unit_ids` passou a exigir `manage_tenant` (gerente/RH devem levar 403 no modo
  live). Fora do escopo: a Stage declarou `df6147c` como dependência. → issue #2.
[finding] gate míope — o lint de fronteiras não vê import relativo; o cliente é tipado pelo schema, não pela
  rota (caminho/método/corpo livres). 0 violações hoje. → issue #3.
[finding] build live emite o chunk do mock (não carregado; conteúdo fictício); o comentário em `main.tsx`
  dizia o contrário e foi corrigido em dc9f6d6. → issue #4.
```
