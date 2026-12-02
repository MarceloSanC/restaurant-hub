---
title: Concept — Stage 2.1 — Unidades da sessão pelo GET /me
description: Escopo, contrato, regras e decisões da Stage que troca o diretório local de unidades pelo GET /me do backend (pedidos #1 e #2)
when-use: Para entender de onde vêm as unidades da sessão; ao mexer no seletor de unidade, em "minha escala" ou no mock de identity
status: review
stage_id: 2.1-workspace-from-api
issue_id: 9
created_at: 2026-12-02
updated_at: 2026-12-02
---

# Concept — Stage 2.1 — Unidades da sessão pelo GET /me

## 1. Escopo

Pedido (orquestração de 2026-12-02): consumir a rota nova `GET /api/v1/me` do backend (issue #258 dele,
PR #273, ADR 0.0.0026, `develop @ 294d3463`) — o pedido #1 de `backend-requests.md`. Corresponde à linha
`2.x-workspace-from-api` de "Próximas Stages" do roadmap; o número 2.1 foi conferido livre em `develop`,
em todas as branches remotas e nas worktrees abertas em 2026-12-02.

### Dentro do escopo

- Regenerar `openapi.snapshot.json` e `generated/types.ts` do backend `294d3463`.
- Promover `/me` a rota real (alias em `schema.ts`, fora de `PLANNED`), com a forma real.
- A lista de unidades da sessão (seletor, início, hub, minha conta, unidades, usuários, funções) passa a ser
  a do `GET /me`; o diretório local de unidades (ADR 0.0.0007 §2) sai, com "Adicionar unidade existente",
  "Remover da lista" e o campo de ids digitados no novo usuário.
- "Minha escala" compõe `GET /units/{u}/my-schedule` só nas unidades do `GET /me`.
- Alcance de função (Renomear/Apagar/editar habilitação) medido sobre as unidades do `GET /me` — fecha a
  lacuna da technical §3 da Stage 3.1.
- Mock de `/me` com o contrato e as regras de visibilidade do backend; testes por papel.
- Validação em modo live com dono, gerente, RH e funcionária, por roteiro versionado (`scripts/live-smoke/`).
- `backend-requests.md` (#1 e #2 atendidos), roadmap, nota no ADR 0.0.0007.

### Fora do escopo (explicitamente)

- Qualquer mudança no backend.
- Listagem de usuários e de restaurantes (#3–#5), edição de unidade (#12): continuam previstas.
- Rota composta de "minha escala" (backend #272) e o "login vinculado" (#17): continuam pedidos.
- Preferência de módulos por navegador (ADR 0.0.0007 §3): continua — não tem rota no backend.
- Issues #3 e #4; o resto da issue #6 (o passeio inteiro da 3.1 não foi trazido).

## 2. Objetivo da Stage

Cada login vê, no modo live, exatamente as unidades que o backend diz que ele enxerga — nem mais (403 ao
usar), nem menos (outro dispositivo vazio) — e nenhuma tela chama uma rota de unidade fora delas.

## 3. Contexto e premissas

- **Dependência:** backend `develop @ 294d3463` (PR #273 mergeado).
- **Premissa:** `GET /me` é a única fonte das unidades. Vínculo alterado depois da leitura só aparece
  quando a consulta expira (5 min) ou a sessão recarrega — o servidor continua decidindo o acesso.

## 4. Contratos

### Consumidos (diff do snapshot `211d02be` → `294d3463`)

- +1 operação: `GET /api/v1/me` (`read_me_api_v1_me_get`), sem parâmetro nem corpo.
- +3 schemas: `MeResponse {user_id, email, role, restaurant: MyRestaurantResponse | null, units: MyUnitResponse[]}`,
  `MyRestaurantResponse {id, name}`, `MyUnitResponse {id, name, timezone}` (sem `restaurant_id`).
- Nenhuma outra deriva: 40 operações, 64 schemas; o resto do snapshot idêntico.
- Diferença para o contrato previsto (`planned.ts` da 1.1): era `{user: UserResponse, restaurant, units: UnitResponse[]}`;
  o real achata a conta (`user_id`, `email`, `role`) e não traz `tenant_id` nem `unit_ids` da conta.
  `role` é `str` no OpenAPI; `schema.ts` o estreita para `Role`.

### Regras do backend que a SPA espelha (ADR 0.0.0026)

| Papel | `restaurant` | `units` |
|---|---|---|
| dono | o dele | todas do restaurante (sem vínculo) |
| gerente, RH, funcionário | o dele | só as dos vínculos |
| admin da plataforma | `null` | nenhuma (mesmo com vínculo gravado) |

Ordem: nome e depois id, ordem do Python (ponto de código). 401 sem credencial ou sujeito inexistente;
403 quando o tenant do token diverge da conta gravada. A rota não lê path, query nem corpo.

### Removidos (internos ao frontend)

- `PLANNED.me`, `PLANNED.unitList`, `MeResponse` de `planned.ts`; `entities/workspace/unit-directory.ts`;
  `AddExistingUnitDialog`; `Workspace.source`; `extraUnitIds` do formulário de novo usuário.

## 5. Invariantes e regras

1. As unidades de qualquer tela de sessão são as do `GET /me`; nenhuma vem do navegador.
2. "Minha escala" não consulta unidade fora do `GET /me` — nem a do path.
3. O mock de `/me` não é mais permissivo que o backend (visibilidade, admin, ordem, 401/403).
4. A UI esconde o que o papel não alcança e trata o 403 mesmo assim.

## 6. Casos de erro e estados

| Situação | O que a interface faz |
|---|---|
| `GET /me` falha (rede, 5xx) | estado de erro com nova tentativa nas telas que dependem dele; "Minha conta" pede o e-mail para redefinir a senha |
| Login sem unidade visível | "Nenhuma unidade visível para você" (escopado) ou "Crie a primeira unidade" (dono) |
| Unidade do path fora do `GET /me` | `unit` nulo, seletor convida a escolher; a tela da unidade mostra o 403 do servidor |
| Vínculo retirado depois do `GET /me` | "minha escala" ignora o 403 daquela unidade (defesa); as outras telas mostram o 403 |

## 7. Decisões

Forks P delegados pela orquestração (opção recomendada; registrados aqui e no relatório).

```
[decision:P] stage-or-issue — Stage nova ou issue avulsa
Escolha: Stage 2.1 (issue #9), a linha `2.x-workspace-from-api` do roadmap · Alternativas: issue de correção sem Stage
Motivo: o roadmap já previa a Stage para este gatilho; muda contrato, mock, ADR 0.0.0007 e várias telas
```

```
[decision:P] drop-local-directory — o que fazer com o diretório local de unidades
Escolha: remover (código, telas e ids digitados à mão) · Alternativas: manter como reserva quando `/me` falha
Motivo: com a rota real a reserva só reintroduziria unidades que o servidor não dá ao login (o defeito que a
  Stage fecha); falha de `/me` vira estado de erro, como qualquer leitura
```

```
[decision:P] my-schedule-source — quais unidades "minha escala" consulta
Escolha: só as do `GET /me`; a unidade do path sai da composição · Alternativas: `/me` + a do path
Motivo: a do path era a origem do 403 no console; quem chega por link a uma unidade que não enxerga não tem
  turno nela (backend ADR 0.0.0026 §2)
```

```
[decision:C] me-order-codepoint — ordem das unidades no mock
Escolha: nome e depois id por ponto de código (`<` de string), não `localeCompare('pt-BR')` · Degrau (C): 1
Base: backend ADR 0.0.0026 §Decision 2 "Sorted by `name`, then `id`, in the use case (Python order)"
```

```
[decision:P] live-script-issue-6 — onde guardar o roteiro da validação live
Escolha: `scripts/live-smoke/me-units.mjs` + README "Validação live", no formato pedido pela issue #6
  (credenciais por ambiente, saída OK/FALHOU em arquivo), referenciando a #6 sem fechá-la · Alternativas:
  registrar o roteiro só no PR
Motivo: encaixe natural no escopo da #6; o passeio da 3.1 (20 passos, admin incluído) continua fora — a #6
  segue aberta para ele
```

## 8. Integrações

- Backend `restaurant-hub @ 294d3463` por HTTP; validação live contra o Postgres local
  (`restaurant-hub-postgres-1`), dados "Cantina Validação".
