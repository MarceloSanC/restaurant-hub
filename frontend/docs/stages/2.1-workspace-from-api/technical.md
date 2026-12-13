---
title: Technical — Stage 2.1 — Unidades da sessão pelo GET /me
description: Tasks e commits, deriva do contrato, gates medidos, o que mudou por tela, validação live (log versionado), decisões e o que não foi verificado
when-use: Para auditar a Stage 2.1 ou retomar a partir dela
status: done
stage_id: 2.1-workspace-from-api
issue_id: 9
created_at: 2026-12-02
updated_at: 2026-12-02
---

# Technical — Stage 2.1 — Unidades da sessão pelo GET /me

Concept: [`concept.md`](concept.md). Backend: `restaurant-hub@294d3463` (`develop`, PR #273 da issue #258).

## 1. Tasks

| Task | Entrega | Commit |
|---|---|---|
| 01 | snapshot e tipos gerados do backend `294d3463`; aliases `MeResponse` (com `role: Role`), `MyRestaurantResponse`, `MyUnitResponse` | `feat(shared.api)` |
| 02 | `/me` real; `useWorkspace` sem fonte local; diretório local, "Adicionar unidade existente", "Remover da lista" e ids digitados removidos; telas sobre `MyUnitResponse`; mock de `/me` com as regras do backend e testes por papel | `feat(identity)` |
| 03 | "minha escala" só nas unidades do `GET /me` (a do path sai da composição), espera e mostra o erro do `/me` | `feat(scheduling)` |
| 04 | teste do alcance de Renomear/Apagar/Editar unidades sobre as unidades do `GET /me` no modo live | `test(job-functions)` |
| 05 | roteiro live versionado (`scripts/live-smoke/me-units.mjs`) e README "Validação live" | `chore(tooling)` |
| 06 | este documento, concept, roadmap, pedidos ao backend, nota no ADR 0.0.0007, log da corrida live | `docs(process)` |

A Task 02 é grande de propósito: tirar `PLANNED.me` e `Workspace.source` quebra o build de todo consumidor
ao mesmo tempo (varredura de tipos), então a promoção e a remoção da ponte local andam no mesmo commit.

## 2. Deriva do contrato e gates

```
[measurement] contrato — OpenAPI do uvicorn do checkout principal do backend (294d3463) × snapshot 211d02be:
  +1 path (/api/v1/me), +3 schemas (MeResponse, MyRestaurantResponse, MyUnitResponse); nenhum path ou schema
  alterado ou removido; `info` idêntico. 40 operações, 64 schemas. Gravado com indent=1 (mesmo formato): o diff
  do arquivo só tem inserções (108 linhas). `gen:api:snapshot` reproduz `generated/types.ts` (+89 linhas).
[measurement] gate local — `npm run check` exit 0 em cada um dos 5 commits de código (task-01 a task-05);
  no último: 92 arquivos, 1.757 testes; cobertura linhas 98,69% · ramos 93,65% · funções 97,43% (piso 90%).
```

## 3. O que mudou por tela

| Tela | Antes (modo live) | Agora |
|---|---|---|
| Seletor de unidade (topo) | unidades do diretório local do restaurante: gerente/RH viam unidades onde não atuam; outro navegador vazio | unidades do `GET /me`, na ordem do servidor; rodapé da barra lateral sem "Unidades do diretório local" |
| Início (gestão e funcionário) | "A API ainda não informa as unidades…" com diretório vazio | "Nenhuma unidade" só quando o `GET /me` vem vazio; números da unidade em foco |
| Configurações → Restaurante e unidades | nome do restaurante "Indisponível"; aviso do diretório; "Adicionar unidade existente" e "Remover da lista"; selo de prévia da listagem | nome do restaurante e todas as unidades pela API; criar unidade atualiza a lista pelo `/me`; edição segue prevista |
| Configurações → Minha conta | e-mail e restaurante "Indisponível"; unidades "guardadas neste navegador"; pedia o e-mail para redefinir a senha | e-mail, restaurante e unidades do `/me`; o e-mail só é pedido se o `/me` falhar |
| Configurações → Usuários (novo usuário) | campo "Outras unidades, pelo identificador" | só as unidades do `/me` como caixas (gerente/RH: as em que atuam) |
| Funções | alcance de Renomear/Apagar/Editar unidades medido sobre o diretório (botão visível numa função só de unidade alheia → 403) | medido sobre o `/me`: o gerente do Centro não vê Renomear em "Sushiman" (só Norte) |
| Minha escala | uma chamada por unidade do diretório + a do path; 403 no console para cada unidade alheia | uma chamada por unidade do `/me` e semana; nenhuma outra |
| Hub | consultava "Unidade Geral" quando não havia unidade conhecida, só para cair em "em desenvolvimento" | sem unidade: "Nenhuma unidade para analisar" |

## 4. Validação contra o backend real (modo live)

**Ambiente.** Backend `restaurant-hub@294d3463` no checkout principal (sem alterar arquivos nem branch):
Postgres do `docker compose` (`restaurant-hub-postgres-1`, 5432, já em `0008` — `make migrate` sem migration
pendente), `python -m uvicorn restaurant_hub.main:app --host 127.0.0.1 --port 8000` pelo venv do backend.
SPA: `VITE_USE_MOCK=false npx vite` na worktree. Dados "Cantina Validação" (Centro e Norte), contas
`*@validacao.dev` da validação da 3.1: dono (`dono.live2`), gerente, RH e Ana, os três vinculados só ao
Centro; gerente e Ana com login vinculado a cadastros do Centro. Nenhum dado criado nem apagado.

**Roteiro:** `scripts/live-smoke/me-units.mjs` (README › "Validação live"), Chrome headless 1360 px, um
contexto de navegador novo por conta (sem storage herdado). **Log da corrida:**
[`live-smoke-me-units.log`](live-smoke-me-units.log) — **30/30 OK**.

| Papel | `GET /me` | Seletor | Funções (Renomear) | Minha escala | 403 / console |
|---|---|---|---|---|---|
| dono | Centro, Norte | Centro, Norte | — | Centro e Norte, 2 semanas | nenhum / limpo |
| gerente | Centro | Centro | 1 de 4 (Garçom; não Sushiman, só Norte; nem as de todas) | só Centro; turno do Bruno na semana seguinte | nenhum / limpo |
| RH | Centro | Centro | 1 de 4 | só Centro | nenhum / limpo |
| funcionária | Centro | sem seletor (papel) | — | só Centro; 1 turno na semana seguinte | nenhum / limpo |

As "chamadas" do log contam também o preflight CORS (`OPTIONS`) de cada `GET`: 2 por unidade e semana.

Antes da Stage, num navegador novo o modo live não tinha unidade nenhuma (diretório vazio); com o
diretório preenchido pelo dono, o gerente via o Norte e "minha escala" gerava um 403 por unidade alheia
(technical §3 da 3.1). A corrida acima é a prova de que nenhuma das duas coisas acontece mais.

## 5. Decisões

As do concept §7, mais as tomadas na execução:

```
[decision:C] me-tenant-claim-mock — 403 de tenant divergente no mock
Escolha: só `GET /me` confere o claim `tenant_id` do token contra a conta gravada (`tokenTenantOf`) ·
  Alternativas: conferir em `actorOf` para toda rota · Degrau (C): 1
Base: backend ADR 0.0.0026 §Decision 3 (o use case de /me confere o tenant); as outras rotas do mock não mudam
  nesta Stage — o mock nunca troca o tenant de uma conta fora de teste
```
```
[decision:C] my-schedule-403-defense — o 403 por unidade em "minha escala"
Escolha: continua ignorado, agora só como defesa (vínculo retirado entre o `/me` e a consulta) · Degrau (C): 1
Base: ADR 0.0.0026 §Consequences — a lista vem da mesma regra de visibilidade que autoriza a rota por unidade
```

## 6. Não verificado

- Troca de vínculo com a sessão aberta (a lista só muda quando o `/me` é relido — até 5 min).
- 401 por sujeito inexistente e 403 por tenant divergente contra o backend real (cobertos no mock e nos
  testes do backend; não há como produzi-los pela SPA sem mexer no banco).
- Larguras de celular e tema escuro no modo live; o admin da plataforma no live (sem tela de unidade; coberto no mock).
- Chave `rh:unit-directory:<tenant>` antiga fica no storage de quem usou a versão anterior: não é lida nem
  apagada (inofensiva; some ao limpar os dados do navegador).

## 7. Auditoria (2026-12-02)

Auditoria de contexto limpo, método `stage-audit` do backend adaptado. Veredito: **aprovada**, sem bloqueante.

```
[measurement] contrato — OpenAPI de `app.openapi()` do backend `294d3463` (checkout principal, sem tocar arquivos)
  × `openapi.snapshot.json`: igualdade estrita do JSON inteiro (`info` inclusive); 40 operações, 64 schemas.
  `gen:api:snapshot` reproduz `generated/types.ts` sem diff.
[measurement] gate local — `npm ci && npm run check` em c845e7f: exit 0; 92 arquivos, 1.757 testes; cobertura
  linhas 98,69% · ramos 93,65% · funções 97,43%. Amostra por commit (árvore limpa, `npm run build` + `vitest run`):
  9624991 (1.749), 5321952 (1.754), 2f90ef8 (1.755) e a70b548 (1.757) exit 0. CI `quality` verde no run 46904358621.
[measurement] mock × backend — `GET /me` do mock (`handlers/identity.ts`) conferido contra `get_my_account.py` e
  `User.can_view_unit`: bypass só de owner/platform_admin; admin sem tenant → `restaurant: null`, `units: []`
  (mesmo com vínculo); escopados só os vínculos do próprio tenant; ordem nome+id; 401 sem token ou sujeito
  inexistente antes do 403 de tenant divergente; nenhum parâmetro lido. Nenhum papel em que o mock dê mais
  unidades que o backend. Sonda no backend real: admin → `{restaurant: null, units: []}`, anônimo → 401,
  gerente em rota do Norte → 403.
[measurement] consumidores — nenhuma tela lê lista de unidades fora de `useWorkspace` (`GET /me`); a única rota
  `/restaurants/{id}/units` usada é o POST de criação. Seletor, minha escala (`MySchedulePage` só `workspace.units`),
  novo usuário (caixas = unidades do `/me`) e alcance de função (`reachesJobFunction` sobre `/me`). Unidade do
  path fora do `/me`: `unit` nulo, seletor "Escolha a unidade" (AppShell.test), minha escala não a consulta e as
  telas da unidade recebem o 403 do servidor — nada dela é exibido.
[measurement] sessão — chave da consulta `['workspace','me', userId]`; `queryClient.clear()` no logout, na sessão
  perdida e quando outra aba troca de conta (`SessionProvider.tsx`). O cache de 5 min não serve dado de outra
  conta no mesmo navegador.
[measurement] validação live refeita pelo auditor — `me-units.mjs` contra `294d3463` + Postgres de validação:
  30/30 OK, exit 0 (depois do conserto abaixo). Roteiro sem credencial embutida e sem dependência nova
  (`package.json` intocado; só módulos `node:`).
[finding] o roteiro live abortava no Windows na limpeza do perfil do Chrome (`rmSync` EPERM 500 ms depois do
  `kill`): sem resumo, sem `LIVE_LOG`, exit 1 numa corrida 30/30. Corrigido em 110a5fa (espera a saída, repete,
  só avisa). Dentro da Stage.
[finding] chave antiga `rh:unit-directory:<tenant>` fica no localStorage depois do logout: nunca lida pelo código,
  não aparece para outra conta; risco baixo (nomes e ids de unidade em repouso num navegador compartilhado).
  Já declarada em §6. Não-issue.
[finding] a ordem do mock usa `<` de string do JS (unidade UTF-16), não ponto de código: só diverge do Python entre
  caracteres fora do BMP e os de U+E000–U+FFFF em nomes de unidade. Sem efeito prático. Não-issue.
```
