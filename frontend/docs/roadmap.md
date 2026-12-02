---
title: Roadmap — restaurant-hub-frontend
description: Steps de produto espelhados do roadmap do backend, com o estado de cada um no frontend (tela pronta contra a API real, tela em prévia contra o mock, ou só descrita)
when-use: Antes de iniciar uma Stage do frontend; ao fechar uma Stage do backend que promove uma rota de prevista a real
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-02
last_reviewed_at: 2026-12-02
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
| 2 | Restaurante e acesso | in_progress (2.7 draft) | **live**: login, redefinição e definição de senha, provisionar restaurante + dono, convidar dono, criar unidade, criar/convidar usuário · **prévia**: listagens e edição de acesso | lacunas #1–#5 de `backend-requests.md` |
| 3 | Equipe da unidade | in_progress (3.10 draft, #41) | **live**: funções (CRUD), funcionários (cadastro, jornada, preferência, indisponibilidades, desligar/recontratar, copiar, apagar, criar login) · **prévia**: vínculo de login (3.10), função por unidade (3.11) | Stages 3.10 e 3.11 do backend |
| 4 | Escala manual publicável | in_progress (4.4–4.8 draft) | **prévia**: criar semana, editor com avaliação ao vivo e aceite de avisos, publicar, leitura, impressão, calendário, minha escala, configuração de validações | Stages 4.4–4.8 do backend; alinhar o contrato quando a 4.5 fechar |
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

> **Deriva do contrato (auditoria de 2026-12-02):** o `develop` do backend (`0fec6519`) já entregou a 3.10,
> a 3.11 e o fuso da unidade — 5 operações a mais que o snapshot e mudança de autorização em
> `POST /job-functions`. As colunas Backend dos Steps 2–3 acima refletem `df6147c`. Promoção: issue #2.

**Legenda de status (Stage):** `draft`, `in_progress`, `review`, `done`, `archived`.

## Próximas Stages (a abrir)

Cada uma é disparada por um evento do backend ou do piloto — não têm data.

| Gatilho | Stage do frontend | O que muda |
|---|---|---|
| Backend entrega `GET /me` / listagens | `2.x-workspace-from-api` | remover o diretório local de unidades; listas de usuários e restaurantes passam a `live` |
| Backend fecha a 3.10 / 3.11 | `3.x-login-link-and-unit-functions` | `gen:api`, promover tipos, tirar o selo de prévia |
| Backend fecha a 4.5 | `4.x-scheduling-live` | alinhar o contrato (nome do discriminador, status de erro), promover tipos; é a maior promoção |
| Backend fecha a 4.6 / 4.7 / 4.8 | `4.y-…` | configuração e notificação `live`; imagem gerada no servidor |
| Stage 6.2 do backend | `6.x-frontend-deploy` | hospedagem do build, CSP, `VITE_API_BASE_URL`/`APP_BASE_URL`, CORS restrito |
| Feedback do piloto | Stages de UX | o critério de sucesso do produto é o feedback dos usuários (overview §4) |
| Primeiro uso em produção | `1.x-e2e-browser` | testes de ponta a ponta em navegador real (Playwright) contra o backend |

## Débitos conhecidos do frontend

| Débito | Onde | Quita quando |
|---|---|---|
| Refresh token em storage legível por script | ADR 0.0.0006 | pedido #6 ao backend |
| Diretório de unidades e módulos por navegador | ADR 0.0.0007 | pedidos #1–#2 |
| O mock de escala é uma aproximação da application do backend | `technical.md` §Simplificações | Stage 4.5 do backend |
| Sem suíte e2e em navegador; houve um passeio manual por script no Chrome (34 telas × papéis × larguras), não versionado | `technical.md` §3 e §6 | Stage `1.x-e2e-browser` |
