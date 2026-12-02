---
title: Technical — Stage 3.1 — SPA ligada ao backend real
description: Tasks e commits, gates medidos, roteiro e resultado da validação contra o backend real, decisões, achados e o que não foi verificado
when-use: Para auditar a Stage 3.1 ou retomar a partir dela
status: review
stage_id: 3.1-backend-live-contract
issue_id: 2
created_at: 2026-12-02
updated_at: 2026-12-02
---

# Technical — Stage 3.1 — SPA ligada ao backend real

Concept: [`concept.md`](concept.md). Backend: `restaurant-hub@211d02be` (`develop`, PR #261 da 4.5).

## 1. Tasks

| Task | Entrega | Commit |
|---|---|---|
| 01 | snapshot e tipos gerados do backend `211d02be` (39 operações) + consequências mínimas no build | `feat(shared.api)` |
| 02 | função por unidade (3.11): criar escolhendo unidades, alcance em renomear/apagar/editar, formulário de funcionário só com funções da unidade, mock com as regras reais | `feat(staff)` |
| 03 | vínculo de login (3.10): `…/login-link` POST/PUT/DELETE, aba Acesso com vincular/trocar/desvincular, mock com a elegibilidade do ADR 3.10.0002 | `feat(staff)` |
| 04 | fuso na criação da unidade; papéis concedíveis derivados do mapa (D-CREATE: RH não cria gerente); `manage_schedule_settings` com o nome real | `feat(identity)` |
| 05 | escala (4.5): tipos reais, forma da faixa, `key` de aceite, códigos e status reais, minha escala por unidade, demanda órfã, mock alinhado | `feat(scheduling)` |
| 05-fix | menu e catálogo de módulos sem selo de prévia na escala (achado do passeio live) | `fix(app)` |
| 05-fix | avaliação do lote publicado com a versão velha → 409 (achado do passeio live) | `fix(scheduling)` |
| 06 | este documento, roadmap e pedidos ao backend | `docs(process)` |

## 2. Gates (medidos em 2026-12-02, `npm run check`, exit 0)

| Gate | Resultado |
|---|---|
| typecheck + lint (fronteiras de camada) | verde |
| testes | 92 arquivos, **1.743 testes** |
| cobertura | linhas 98,7% · ramos 93,8% (piso 90%) |
| build | verde |
| `gen:api:snapshot` | reproduz `generated/types.ts` sem diff a partir do snapshot novo |

## 3. Validação contra o backend real (modo live)

**Ambiente.** Backend `restaurant-hub@211d02be` no checkout principal (sem alterar arquivos nem branch):
Postgres do `docker compose` (`restaurant-hub-postgres-1`, 5432), `make migrate` (0004 → 0008), uvicorn em
`127.0.0.1:8000` sem `--reload`, e-mails pelo `ConsoleSender` (o link de definir senha sai no stdout). SPA:
`VITE_USE_MOCK=false npx vite` na worktree. Navegador: Chrome 1360 px headless via `puppeteer-core`
(scripts fora do repositório). Um admin da plataforma foi inserido direto no banco local (não há rota que
crie `platform_admin`, por desenho); todo o resto foi criado pela SPA.

**Roteiro e resultado** (cada linha é uma verificação do script; ✅ = passou):

| # | Papel | Passo | Resultado |
|---|---|---|---|
| 1 | admin | provisiona restaurante + dono (convite por e-mail) | ✅ |
| 2 | dono | define a senha pelo link do convite e entra | ✅ |
| 3 | dono | cria Centro (São Paulo) e Norte (Manaus) com fuso; a resposta real traz `timezone` | ✅ |
| 4 | dono | convida gerente e RH no Centro (`POST /users/invitations`); ambos definem a senha | ✅ |
| 5 | RH | "Novo usuário" oferece só RH e Funcionário; `POST` de gerente pelo RH → **403** (D-CREATE); RH convida RH → 201 | ✅ |
| 6 | dono | cria "Cozinheiro" e "Atendente" (todas as unidades) e "Sushiman" só no Norte | ✅ |
| 7 | gerente | cria "Garçom": sem opção "todas", Centro pré-marcado → **201 sem 403** | ✅ |
| 8 | gerente | não vê renomear/apagar em função de todas as unidades; backend: criar sem `unit_ids` → 403, renomear "Cozinheiro" → 403 | ✅ |
| 9 | — | `GET /units/{Centro}/job-functions` = Atendente, Cozinheiro, Garçom (sem Sushiman) | ✅ |
| 10 | dono | cadastro no Centro oferece só funções da unidade; cadastra Ana (Atendente, 44 h) e Bruno (Cozinheiro, 40 h); backend recusa Sushiman no Centro → 409 | ✅ |
| 11 | dono | cria o login da Ana com link em mãos; Ana define a senha por ele | ✅ |
| 12 | dono | vincular e-mail desconhecido → 404 com mensagem acionável; vincula o gerente ao Bruno (POST), troca para o dono (PUT), desvincula (DELETE), revincula o gerente | ✅ |
| 13 | gerente | Escalas sem "em desenvolvimento"; cria a semana (`POST …/schedules`) e cai no editor | ✅ |
| 14 | gerente | turno 08:00–20:00, demandas Atendente e Cozinheiro, aloca Ana e Bruno; a avaliação ao vivo traz os avisos de teto diário | ✅ |
| 15 | gerente | aceita os avisos e publica (`POST …/publications`): versão sobe, 2 alocados; faixa na forma real (`start`/`end` sem offset) | ✅ |
| 16 | — | avaliar com a versão velha → 409 `schedule_version_conflict` (`changed_neighbour_id: null`) | ✅ |
| 17 | gerente | calendário da semana mostra a alocação; escalas anteriores (`?before&limit`) sem `tenant_id` | ✅ |
| 18 | RH | lê a escala, não vê "Editar escala"; publicar → 403 | ✅ |
| 19 | Ana | "minha escala" mostra o turno 08:00–20:00 (`GET /units/{u}/my-schedule`) | ✅ |
| 20 | gerente | "minha escala" mostra o turno do cadastro do Bruno (vínculo 3.10) | ✅ |

**O passeio achou dois defeitos, corrigidos na própria Stage:**
1. O menu e o catálogo de módulos ainda marcavam Escalas, Calendário e Minha escala como "Prévia" (as
   telas já não eram) — commit `fix(app)`.
2. Depois de publicar, a invalidação da escala refazia a avaliação do lote antigo com `expected_version`
   velho e o backend respondia 409 (sem efeito visível, mas tráfego e um erro no console) — commit
   `fix(scheduling)`; o teste do fluxo de publicação trava que nenhuma avaliação sai depois de publicar.
   Reconferido ao vivo: depois do conserto, o único 409 do log é o que o script provoca de propósito (#16).

**Observado e não corrigido (limites conhecidos, registrados em `backend-requests.md`):**
- Sem `GET /me`, o diretório local é por restaurante, não por usuário: o gerente do Centro vê a unidade Norte
  nas listas (o servidor responde 403 ao usá-la). Em "minha escala", cada unidade que o ator não alcança gera
  um 403 no console, ignorado pela composição.
- Gerente/RH/funcionário em outro navegador não têm unidades até o dono registrá-las ali (ADR 0.0.0007).

## 4. Decisões

As do concept §7 (P e C), mais as tomadas na execução:

```
[decision:C] server-acceptance-key — chave de aceite
Escolha: o cliente ecoa `violation.key` como recebeu, em vez de recalculá-la · Degrau (C): 1
Base: backend concept 4.5 §4.2 ("O cliente ecoa a key como a recebeu"; operational_days comparado como tupla)
```
```
[decision:C] grantable-roles-derived — papéis concedíveis
Escolha: derivar de "o ator detém todas as permissões do papel" sobre o espelho do mapa (só permissões que o
  backend conhece), em vez de lista fixa · Degrau (C): 1
Base: backend `required_permissions_for_role` + D-CREATE (concept 4.5 §7); a lista fixa já divergiu uma vez
```
```
[decision:P] module-scheduling-live — o módulo Escala passa a "Disponível"
Escolha: sim; configuração (4.8), e-mail (4.6) e auto-preenchimento (Step 5) mantêm o selo na própria tela
Motivo: montar, publicar e consultar são reais; o selo no menu induzia a achar que nada funcionava
```
```
[decision:C] unit-edit-gap — edição de unidade
Escolha: `PLANNED.unitEdit` vira lacuna sem Stage (era "4.4"): a 4.4 criou a coluna, não a rota · Degrau (C): 1
Base: OpenAPI de 211d02be — não há PATCH /units/{id}
```

## 5. Simplificações do mock que continuam

- Os códigos de erro de domínio da escala são derivados do texto da exceção (`refusals.ts` › `DOMAIN_REFUSALS`).
- A habilitação de função não tem a escrita condicional do backend (corrida entre dois PUTs).
- O vínculo de login não revoga sessões ao trocar/desvincular.

## 6. Não verificado

- Recusa otimista por **vizinha** (`changed_neighbour_id` preenchido): o aviso "a escala da semana vizinha foi
  alterada" tem código, mas nem o mock nem o passeio produziram o caso.
- `missing_staff_records` (409) e `inactive_allocations_in_use` contra o backend real.
- Larguras de celular e tema escuro no modo live (o passeio foi só 1360 px, tema claro).
- Impressão.
