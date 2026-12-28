---
title: Roadmap — restaurant-hub-frontend
description: Steps de produto espelhados do roadmap do backend, com o estado de cada um no frontend (tela pronta contra a API real, tela em prévia contra o mock, ou só descrita)
when-use: Antes de iniciar uma Stage do frontend; ao fechar uma Stage do backend que promove uma rota de prevista a real
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-13
last_reviewed_at: 2026-12-13
---

# Roadmap — restaurant-hub-frontend

> Espelha os **Steps de produto** de `restaurant-hub/docs/roadmap.md`. Um Step só é `done` quando
> backend **e** frontend entregam (regra do roadmap do backend). Hierarquia Step → Stage → Task e
> convenções: herdadas de `restaurant-hub/docs/PIPELINE.md` §4 e `CONVENTIONS.md`.

## Estado do frontend por Step

Legenda da coluna **Frontend**: `live` = telas funcionam contra a API real · `prévia` = telas completas
contra o servidor mock, com o contrato previsto (ADR 0.0.0003/0.0.0004) · `descrito` = página do módulo
explica o escopo; não há contrato para construir tela.

| Step | Resultado de negócio | Backend | Frontend | Falta para `done` |
|---|---|---|---|---|
| 1 | Fundação do repositório | done | done (Stage 1.1) | — |
| 2 | Restaurante e acesso | in_progress | **live**: login, redefinição e definição de senha, provisionar restaurante + dono, convidar dono, criar unidade (com fuso), criar/convidar usuário (papéis concedíveis do mapa real), conta e unidades da sessão pelo `GET /me` (Stage 2.1) · **prévia**: listagens de usuários e restaurantes, edição de acesso, edição de unidade | lacunas #3–#5 e #12 de `backend-requests.md` |
| 3 | Equipe da unidade | backend: 3.10 e 3.11 entregues | **live** (Stage 3.1): funções por unidade (criar, habilitar, renomear/apagar com alcance), funcionários (cadastro, jornada, preferência, indisponibilidades, desligar/recontratar, copiar, apagar, criar login), vínculo de login (vincular, trocar, desvincular) | lacunas #10–#11 |
| 4 | Escala manual publicável | in_progress (4.5, 4.6 e 4.8 entregues; 4.7 a fazer) | **live** (Stages 3.1 e 4.1): tela única de Escala (dia/semana/mês) editável no cartão do dia, com avaliação ao vivo e aceite de avisos, rascunho por semana no navegador, copiar a semana anterior, publicar, impressão, minha escala (por unidade); configuração de calendário, validações e e-mail de publicação, editável pelo dono e em somente leitura para gerente e RH, com a semana de todo papel calculada pela configuração real (4.8 e 4.6, issues #316 e #319) · **prévia**: imagem (4.7) | Stages 4.6–4.8 do backend; #194 do backend antes do piloto |
| 5 | Auto-preenchimento | not_started | **prévia**: proposta + aplicar no lote do editor | Stages 5.1–5.2 |
| 6 | Implantação piloto | not_started | build estático pronto; falta hospedagem, CSP e `APP_BASE_URL` | Stage do front de deploy (a abrir junto com a 6.2) |
| 7 | Ponto (Control iD) | not_started | **prévia**: sincronizar, previsto × realizado, tolerâncias | Stages 7.1–7.4 |
| 8 | Hub v1 | not_started | **prévia**: painéis por unidade e Unidade Geral | Stages 8.1–8.2 |
| 9 | Estoque de insumos | not_started | descrito | Step a decompor no backend |
| 10 | Integração Eyemobile | not_started | descrito | idem |
| 11 | Pedidos em mesa | not_started | descrito | idem |
| 12 | Delivery | not_started | descrito | idem |
| 13 | Auto-cadastro e cobrança | not_started | descrito | idem |

## Tabela de Stages

| Stage | Título | Status | Depende de |
|---|---|---|---|
| `1.1-spa-v1` | SPA v1: fundação + todas as telas (reais e em prévia) — [concept](stages/1.1-spa-v1/concept.md), [technical](stages/1.1-spa-v1/technical.md) | done | backend `df6147c` |
| `3.1-backend-live-contract` | SPA ligada ao backend real: 3.10, 3.11, fuso e as 7 rotas da 4.5 promovidas; validada em modo live — [concept](stages/3.1-backend-live-contract/concept.md), [technical](stages/3.1-backend-live-contract/technical.md) | done | backend `211d02be` |
| `2.1-workspace-from-api` | Unidades da sessão pelo `GET /me`: diretório local removido, "minha escala" só nas unidades do servidor; validada em modo live por roteiro versionado — [concept](stages/2.1-workspace-from-api/concept.md), [technical](stages/2.1-workspace-from-api/technical.md) | done | backend `294d3463` |
| `4.1-single-schedule-screen` | Tela única de Escala editável na semana: turno → função → funcionário no cartão do dia, rascunho por semana, copiar a semana anterior; saem a lista, a leitura e o editor por semana — [concept](stages/4.1-single-schedule-screen/concept.md) | done | backend 4.5 |

> **Deriva do contrato:** resolvida pela Stage 2.1 (issue #9) — snapshot regravado do backend `294d3463`
> (40 operações; a única diferença para `211d02be` é `GET /me`).

**Legenda de status (Stage):** `draft`, `in_progress`, `review`, `done`, `archived`.

## Próximas Stages (a abrir)

Cada uma é disparada por um evento do backend ou do piloto — não têm data.

| Gatilho | Stage do frontend | O que muda |
|---|---|---|
| Backend entrega listagens de usuários / restaurantes | `2.x-…` | listas de usuários e restaurantes passam a `live` (o `GET /me` já foi consumido pela 2.1) |
| Backend fecha a 4.6 / 4.7 / 4.8 | `4.y-…` | configuração e notificação `live`; imagem gerada no servidor |
| Stage 6.2 do backend | `6.x-frontend-deploy` | hospedagem do build, CSP, `VITE_API_BASE_URL`/`APP_BASE_URL`, CORS restrito |
| Feedback do piloto | Stages de UX | o critério de sucesso do produto é o feedback dos usuários (overview §4) |
| Primeiro uso em produção | `1.x-e2e-browser` | testes de ponta a ponta em navegador real (Playwright) contra o backend |

## Débitos conhecidos do frontend

| Débito | Onde | Quita quando |
|---|---|---|
| Refresh token em storage legível por script | ADR 0.0.0006 | pedido #6 ao backend |
| Módulos por navegador (o diretório de unidades saiu na 2.1) | ADR 0.0.0007 | configuração de módulos no servidor (Step 13) |
| O mock de escala é uma aproximação da application do backend (códigos de erro derivados do texto) | `stages/3.1-backend-live-contract/technical.md` §5 | — (o contrato já é o real; o mock segue como oráculo de teste) |
| Sem suíte e2e em navegador; há roteiros live versionados por Stage (`scripts/live-smoke/`, desde a 2.1; o passeio por papel da 3.1 virou `roles.mjs`, issue #293 do monorepo) | issue #6 | Stage `1.x-e2e-browser` |
