---
title: Concept — Stage 1.1 — SPA v1
description: Escopo, contratos, invariantes e decisões da primeira Stage do frontend — fundação e todas as telas, reais e em prévia
when-use: Para entender o que a Stage entrega e por quê; ponto de partida de qualquer Stage seguinte do frontend
status: review
stage_id: 1.1-spa-v1
created_at: 2026-11-09
updated_at: 2026-11-16
---

# Concept — Stage 1.1 — SPA v1

## 1. Escopo

Pedido do sponsor (2026-11-09): criar **todo** o frontend do restaurant-hub em TypeScript, em uma única
etapa, com a arquitetura e os padrões corretos (com levantamento antes), usando as melhores skills
públicas de design e frontend; tela para toda funcionalidade do backend — implementada ou só prevista —,
inclusive configuração e customização de features.

### Dentro do escopo

- Repositório `restaurant-hub-frontend` com a fundação: build, lint de arquitetura, testes, CI, docs.
- Cliente HTTP tipado pelo OpenAPI real; sessão com renovação segura; shell responsivo.
- Tela para cada fluxo do inventário (`survey-backend.md` §E): 42 fluxos.
  - **reais** (27 operações do backend): acesso, plataforma, unidades, usuários, funções, funcionários;
  - **previstos** (Stages 3.10, 3.11, 4.5–4.8, Steps 5, 7, 8): tela completa contra o servidor mock;
  - **não decompostos** (Steps 9–13): página do módulo descrevendo o escopo.
- Configuração: validações e calendário da escala, notificação de publicação, tolerâncias do ponto,
  módulos visíveis, aparência (tema, acento, densidade).
- Skills públicas de design/frontend instaladas, fixadas e adaptadas.

### Fora do escopo (explicitamente)

- Qualquer mudança no backend — as lacunas viram pedidos em `backend-requests.md`.
- Deploy/hospedagem (Step 6), CSP, monitoramento.
- Testes em navegador real (Playwright) e validação visual com o piloto.
- i18n (PT-BR na v1 — overview §3) e app nativo.
- Criar o repositório no GitHub, issues e PR: é ação externa — fica para o sponsor.

### Vínculo com o roadmap

Primeira Stage do roadmap do frontend ("ROADMAP-2" citado no roadmap do backend). Cobre a parte de
frontend dos Steps 1–3 contra a API real e antecipa, em prévia, os Steps 4, 5, 7 e 8.

## 2. Objetivo da Stage

O produto inteiro navegável de ponta a ponta — hoje no modo demonstração, e no backend real para tudo o
que o backend já entrega — de forma que cada Stage futura do backend vire, no frontend, uma promoção de
contrato (previsto → real) e não uma tela nova.

## 3. Contexto e premissas

- **Premissa 1**: o contrato previsto da escala segue os DTOs da application do backend (Stage 4.3 `done`);
  a forma HTTP é suposição declarada (ADR 0.0.0003).
- **Premissa 2**: o mock é uma aproximação fiel o bastante para desenhar a interação; não substitui o
  backend como autoridade de regra.
- **Premissa 3**: o piloto opera 1 unidade (ASSUM-4 do overview) — a ponte do diretório local de unidades
  é tolerável até `GET /me` existir.
- **Dependência**: backend em `develop @ df6147c`.

## 4. Contratos

### Consumidos
- OpenAPI do backend (`openapi.snapshot.json`): 22 paths, 27 operações, 32 schemas.
- Envelope de erro `{detail, type}`; JWT com `sub`, `role`, `tenant_id`, `sid`, `exp`.

### Introduzidos (internos ao frontend)
- Porta de transporte e porta de autenticação do cliente HTTP (`shared/api`).
- Registro `PLANNED` de disponibilidade por recurso.
- Contratos previstos de `planned.ts` (INFERRED).

## 5. Invariantes e regras

1. Import só para a direita: `app → features → entities → shared`; `mocks → shared` (lint).
2. Toda chamada de rede passa por `apiFetch`; `/auth/refresh` só por `entities/session/refresh.ts`.
3. Rota prevista nunca chama a rede no modo live; nunca é servida pelo mock no modo live.
4. Horário de parede (escala, indisponibilidade) nunca é convertido de fuso.
5. A UI esconde o que o papel não pode, e trata o 403 mesmo assim — o servidor é a autoridade.
6. Toda tela de dados tem os quatro estados; toda tela de recurso previsto declara que é prévia.
7. Nada de cor crua nem `dark:` — só tokens; texto de interface em PT-BR.

## 6. Casos de erro e estados

| Situação | O que a interface faz |
|---|---|
| 401 em rota autenticada | renova uma vez e repete; se falhar, volta ao login guardando o destino |
| 403 | estado "Acesso negado" (unidade não visível também é 403 no backend) |
| 404/409/422 de domínio | mostra o `detail` do servidor no formulário ou diálogo |
| 422 de schema | "dados em formato inválido" — não deveria ocorrer: o cliente valida antes |
| 500 `internal_error` em convite | avisa que a conta foi gravada e o e-mail falhou; caminho: "esqueci minha senha" |
| Rede fora | "não foi possível conectar" com tentar de novo; não desloga |
| Rota prevista no modo live | "Recurso em desenvolvimento" + Stage do backend |
| Link de definir senha inválido/expirado | explica os prazos e oferece pedir link novo |
| Conflito de versão ao publicar a escala | avisa que outra pessoa publicou e oferece recarregar |

## 7. Decisões técnicas relevantes

Registradas nos ADRs, no formato `[decision]` da skill `evidence-resolution`:

| ADR | Decisão | Classe |
|---|---|---|
| 0.0.0001 | camadas com `entities` + lint por pasta | C |
| 0.0.0002 | TS strict; formulários com zod; validação espelhada; **política de senha 12 caracteres sem composição** | E (ASVS conferido) |
| 0.0.0003 | tipos reais gerados × previstos separados; forma HTTP assumida da escala | C |
| 0.0.0004 | modos live/mock; mock como transporte; rota prevista no live = "em desenvolvimento" | C + P delegado |
| 0.0.0005 | gate único, cobertura global sem deny-list | C |
| 0.0.0006 | sessão em localStorage; refresh single-flight entre abas | E + C (risco declarado) |
| 0.0.0007 | diretório local de unidades; módulos por navegador | P delegado |

As decisões tomadas pelas sessões de implementação (texto de tela, fluxos, convenções de contrato
previsto) estão consolidadas no `technical.md` §Decisões.

### Modo de gate
`batch`: gates por frente de trabalho na sua worktree; `npm run check` completo na branch de integração
antes de fechar a Stage.

## 8. Integrações

- Backend `restaurant-hub` por HTTP (`VITE_API_BASE_URL`), CORS hoje aberto.
- Nenhuma integração de terceiros no frontend (Control iD e Eyemobile são do backend).
