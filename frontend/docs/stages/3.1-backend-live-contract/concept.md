---
title: Concept — Stage 3.1 — SPA ligada ao backend real (contrato de 3.10, 3.11, fuso e 4.5)
description: Escopo, contratos, regras e decisões da Stage que promove a "real" as rotas que o backend passou a servir depois de df6147c e corrige as telas afetadas
when-use: Para entender o que a Stage entrega e por quê; ao promover a próxima rota prevista
status: review
stage_id: 3.1-backend-live-contract
issue_id: 2
created_at: 2026-12-02
updated_at: 2026-12-02
---

# Concept — Stage 3.1 — SPA ligada ao backend real

## 1. Escopo

Pedido (orquestração de 2026-12-02): ligar a SPA ao backend real, começando pela issue #2 (deriva do
OpenAPI). A Stage 1.1 foi construída contra `restaurant-hub@df6147c` (27 operações); o `develop` do
backend em `211d02be` serve **39 operações** e mudou regras de autorização.

### Dentro do escopo

- Regenerar `openapi.snapshot.json` e `generated/types.ts` do backend `211d02be`.
- Promover a reais (sair de `planned.ts`/`PLANNED`, alias em `schema.ts`):
  - **3.10** vínculo de login — `POST`/`PUT`/`DELETE …/employees/{e}/login-link` (vincular, trocar, desvincular);
  - **3.11** função por unidade — `all_units`/`unit_ids` no próprio `GET /job-functions`,
    `GET /units/{u}/job-functions`, `PUT /job-functions/{id}/units`, `unit_ids` na criação;
  - **fuso da unidade** na criação (`timezone`) e na resposta;
  - **4.5** escala — as 7 rotas S1–S7 (criar, ler, avaliar, publicar, calendário, anteriores, minha escala).
- Corrigir as telas que o contrato real quebra: criar função escolhendo unidades; renomear/apagar
  função só com alcance sobre a habilitação; papéis que cada papel pode criar (D-CREATE do backend:
  `hr` não cria `manager`); escala com a forma real (faixa sem `time_range`, erros 422/409 com `code`
  real, "minha escala" por unidade).
- Alinhar o servidor mock às mesmas regras (ele é o oráculo dos testes).
- Validar em modo `live` contra o backend local, com papéis diferentes.
- Atualizar `docs/roadmap.md` e `docs/backend-requests.md`.

### Fora do escopo (explicitamente)

- Qualquer mudança no backend (lacunas novas viram pedidos em `backend-requests.md`).
- Rotas que continuam previstas: `GET /me`, listagens/edição de usuários e restaurantes, edição de
  unidade, configuração de escala (4.8), notificação (4.6), imagem (4.7), auto-preenchimento (Step 5),
  ponto, hub, healthcheck, trilha de alterações da escala.
- Issues #3 (lint de import relativo / cliente tipado por rota) e #4 (chunk do mock no build live).

### Vínculo com o roadmap

Absorve as duas linhas de "Próximas Stages" disparadas pelo backend — `3.x-login-link-and-unit-functions`
e `4.x-scheduling-live` — numa só, porque o backend fechou 3.10, 3.11 e 4.5 antes de qualquer uma
começar e as duas mexem no mesmo snapshot (um só `gen:api`).

## 2. Objetivo da Stage

Toda tela cuja rota o backend já serve funciona no modo `live`, com o comportamento que o backend
impõe (quem pode o quê, que erro sai), e nenhuma delas aparece mais como prévia.

## 3. Contexto e premissas

- **Dependência:** backend `develop @ 211d02be` (Stage 4.5 mergeada, PR #261).
- **Premissa 1:** o calendário operacional sem configuração gravada é o default do backend
  (segunda-feira, corte 05:00) — a configuração é da 4.8 e continua prevista; a SPA já recua a esse
  default quando a leitura não está disponível.
- **Premissa 2:** o modo `live` continua sem `GET /me` (pedido #1): as unidades vêm do diretório
  local (ADR 0.0.0007).

## 4. Contratos

### Consumidos (diff do snapshot `df6147c` → `211d02be`)

- +12 operações: 2 da 3.11, 3 da 3.10, 7 da 4.5. +29 schemas (25 de escala).
- Alterados: `JobFunctionResponse` (+`all_units`, `unit_ids`), `CreateJobFunctionRequest`
  (+`unit_ids`, fechado), `CreateUnitRequest`/`UnitResponse` (+`timezone`).
- Escala — diferenças para o contrato previsto da 1.1:

| Ponto | Previsto (1.1) | Real (4.5) |
|---|---|---|
| Faixa | `time_range: {start, end, break_minutes}` | `start`, `end`, `break_minutes` na própria faixa e em `enable_band` |
| Resumo | com `tenant_id` | sem `tenant_id` |
| Demanda | — | `function_enabled_in_unit` (demanda órfã) |
| Violação | sem `key` | `key` (identidade de aceite) |
| Bloqueio / aviso sem aceite | 409 | **422** (`blocking_violations`, `unacknowledged_violations`) |
| Conflito de versão | `version_conflict` | `schedule_version_conflict` (+`changed_neighbour_id`) |
| Período já coberto | `period_taken` | `schedule_period_taken` |
| Operação inválida | `invalid_operation` | `invalid_schedule_request` e os códigos de domínio (`invalid_time_range`, `duplicate_*`…) |
| Minha escala | `GET /me/schedule` (composta) | `GET /units/{u}/my-schedule` (por unidade), turno sem `unit_id` |

### Introduzidos (internos ao frontend)

- `PLANNED.scheduleChanges` (trilha de alterações, sem Stage no backend — pedido #16): a rota só do
  mock deixa de herdar a marca da escala inteira.

## 5. Invariantes e regras

1. Nenhuma rota que o backend serve leva `planned`; nenhum tipo dela vive em `planned.ts`.
2. O mock responde as rotas promovidas com a forma e as regras do backend real (status, `code`, quem pode).
3. A UI esconde o que o papel não pode, espelhando as regras do backend, e trata o 403 mesmo assim.
4. Instantes de faixa continuam ingênuos (sem offset) nos dois sentidos.

## 6. Casos de erro e estados

| Situação | O que a interface faz |
|---|---|
| Gerente/RH cria função sem unidade | não acontece: o formulário exige ao menos uma das unidades dele |
| Gerente/RH renomeia/apaga função de "todas as unidades" ou com unidade que não vê | botões escondidos; 403 tratado no diálogo |
| Vincular conta que não existe, de outro restaurante ou sem acesso à unidade | 404 do backend → "nenhuma conta com este e-mail pode ser vinculada a esta unidade" |
| Conta já vinculada a outro cadastro da unidade | 409 → mensagem do servidor |
| Publicar com bloqueio (422 `blocking_violations`) | painel de violações, publicar desabilitado |
| Publicar com aviso sem aceite (422 `unacknowledged_violations`) | pede o aceite |
| Conflito de versão (409) | "outra pessoa alterou" + recarregar; vizinha mudou → reenviar |
| Registro alocado ausente em staff (409 `missing_staff_records`) | mensagem do servidor; a edição fica travada (issue #194 do backend) |
| Função não habilitada na unidade (409 `job_function_not_enabled_in_unit`) | mensagem no editor |

## 7. Decisões

Forks P delegados pela orquestração (opção recomendada; registrados aqui e no `technical.md`).

```
[decision:P] one-stage — promover 3.10, 3.11, fuso e 4.5 numa Stage só
Escolha: uma Stage (3.1) · Alternativas: 3.x e 4.x separadas
Motivo: um único gen:api e snapshot; o backend já fechou tudo; telas de equipe e escala testadas juntas no live
```

```
[decision:P] create-function-scope — onde nasce uma função criada na tela
Escolha: dono escolhe "todas as unidades" (padrão) ou unidades específicas; gerente/RH escolhem entre as
  unidades que enxergam, com a unidade em foco pré-marcada · Alternativas: sempre a unidade em foco; sempre perguntar
Motivo: espelha a regra do backend (ADR 3.11.0001 §4) sem 403 previsível e mantém o caso comum em um clique
```

```
[decision:C] rename-delete-reach — quem vê "Renomear"/"Apagar" numa função
Escolha: a mesma regra da edição de unidades: dono sempre; gerente/RH só se a função não vale em "todas"
  e todas as unidades dela estão entre as suas · Degrau (C): 1
Base: backend ADR 0.0.0023 (issue #207) — renomear e apagar exigem alcance sobre a habilitação gravada
```

```
[decision:C] my-schedule-composition — "minha escala" com várias unidades
Escolha: a SPA chama `GET /units/{u}/my-schedule` para cada unidade que conhece e junta os turnos,
  rotulando a unidade pela chamada · Alternativas: só a unidade em foco · Degrau (C): 2
Base: backend concept 4.5 D-OWN ("a rota por unidade é a primitiva que a composta reusa"; issue #258)
```

```
[decision:P] orphan-demand — demanda cuja função deixou de valer na unidade
Escolha: selo "função fora da unidade" na demanda (editor e leitura); o editor só deixa reduzir ou
  retirar a demanda — aumentar vagas é 409 `job_function_not_enabled_in_unit` no servidor (ADR 4.3.0005
  §1), e a alocação segue a regra de sempre (§4) · Alternativas: esconder a demanda
Motivo: backend D-ORPHAN — "fica, não bloqueia edição alheia e aparece como demanda descoberta"
```

## 8. Integrações

- Backend `restaurant-hub @ 211d02be` por HTTP; validação em `live` contra Postgres local.
