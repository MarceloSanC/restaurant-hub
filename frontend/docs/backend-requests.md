---
title: Pedidos ao backend — lacunas da API encontradas ao construir a SPA
description: O que o frontend precisa e o backend ainda não expõe nem tem Stage prevista, em ordem de impacto no piloto
when-use: Ao planejar Stages do backend; ao abrir issue no restaurant-hub; ao remover uma ponte local do frontend
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-28
---

# Pedidos ao backend

Levantados na Stage 1.1 do frontend contra `restaurant-hub @ df6147c` (catálogo em
`docs/stages/1.1-spa-v1/survey-backend.md` §A.9 e §D.15) e revistos na Stage 3.1 contra `211d02be`
(validação em modo live, `stages/3.1-backend-live-contract/technical.md` §3). Cada item diz o que a SPA faz
hoje no lugar. **Fora os indicados aqui, nenhum virou issue no repositório do backend** — abrir é decisão do
sponsor. O #1 e o #2 foram atendidos pela issue #258 do backend (`GET /me`) e consumidos na Stage 2.1 do frontend; o #17
tem dono lá na issue #272 (rota composta de "minha escala").

| # | Pedido | Por que | O que a SPA faz hoje | Sai quando |
|---|---|---|---|---|
| 3 | **Listar usuários** + status da conta (pendente/ativa) | Quem convidou não vê quem já aceitou; não dá para saber quem tem acesso | lista só no modo mock; no live a tela mostra só os formulários de criar/convidar | `GET /users` |
| 4 | **Editar acesso** (papel e unidades) e **desativar conta** | Vínculo usuário↔unidade só é definido na criação; não há como corrigir nem cortar acesso de um gerente que saiu | idem #3 | rotas de edição/desativação (o roadmap do backend lista "desativar conta" e "mudar o papel" como `non_goals` — nenhuma Stage as entrega) |
| 5 | **Listar restaurantes** (admin da plataforma) | Admin provisiona e não vê o que existe; "convidar dono extra" exige o id | lista da sessão atual + campo para informar o id | `GET /restaurants` |
| 6 | **Refresh token em cookie httpOnly + SameSite** (ou equivalente) | O refresh vai no corpo JSON e a SPA precisa guardá-lo em storage legível por script — não atende plenamente o ASVS 4.0.3 V3.2.3 | localStorage com mitigação (ADR 0.0.0006) | o backend oferecer transporte por cookie |
| 7 | **Política de senha no servidor** | Hoje aceita senha vazia; a SPA impõe 12 caracteres (ASVS V2.1.1), mas outro cliente não | validação só no cliente (ADR 0.0.0002) | validação no use case de definir senha |
| 8 | **`APP_BASE_URL` apontando para a origem da SPA** | O link do e-mail é `{APP_BASE_URL}/definir-senha?token=` e o default aponta para a porta da API | a SPA tem a rota `/definir-senha`; falta a configuração no deploy | configuração (Step 6) |
| 9 | **CORS restrito** à origem da SPA | Hoje qualquer origem é aceita com credenciais (FIXME no código) | — | Step 6 |
| 10 | **`GET` de um funcionário por id** | A tela de detalhe lê a lista inteira da unidade (com desligados) para achar um | lê da listagem em cache | rota de leitura |
| 11 | **Reemitir o link entregue em mãos** | O `setup_link` sai uma vez; quem não tem e-mail e perde o link fica sem caminho | a tela avisa que não dá para mostrar de novo | rota de reemissão (gatilho da issue #82) |
| 12 | **Editar unidade** (renomear, trocar o fuso) | Não há rota. O fuso existe desde a 4.4 e é escolhido na criação (Stage 3.1 do frontend), mas não muda depois | tela pronta, marcada como prévia (lacuna sem Stage) | rota de edição |
| 13 | **Erro de validação que diga o campo** (ou catálogo de códigos estável) | O 422 de schema é constante; a SPA duplica as regras para apontar o campo | validação espelhada no cliente | decisão do backend (o corpo é uma constante em `error_handlers.py` › `_VALIDATION_422_BODY`) |
| 14 | **Limites de tamanho** em nomes e listas | Nome de 5 MiB é aceito; alguns extremos dão 500 (auditoria de 2026-09-28) | tetos no cliente (nome ≤ 120, horas ≤ 80) | validação no domínio |

## Pedidos da escala (descobertos no editor; a 4.5 fechou sem atendê-los)

| # | Pedido | Por que | O que a SPA faz hoje |
|---|---|---|---|
| 15 | **Calendário fotografado na resposta da escala** (`week_start`, `day_cutoff` em `ScheduleResponse`) | A escala mantém o calendário em que nasceu; o formulário de turno precisa do corte DAQUELA escala para prever o dia operacional | usa o calendário do restaurante, lido por todo papel (#18 atendido); o servidor continua decidindo o dia |
| 16 | **Leitura da trilha de alterações** da escala (autor, instante, versão) | A trilha é gravada (ADR 4.3.0004 do backend), mas não há use case de leitura (a 4.5 a declarou fora do escopo) | rota só do mock (`GET …/schedules/{id}/changes`, `PLANNED.scheduleChanges`); no modo live o bloco "última alteração" não aparece |
| 17 | **"Minha escala" dizer se o login está vinculado** a algum cadastro | Resposta vazia não distingue "sem turnos no período" de "login sem cadastro"; com a rota por unidade, também não diz em quais unidades o login tem cadastro (o `GET /me` diz onde o login **enxerga**, não onde tem cadastro — ADR 0.0.0026 do backend) | infere pelo papel; compõe uma chamada por unidade do `GET /me` (backend #272 cobre a rota composta) |

## Atendidos

Fechados na Stage 3.1 do frontend (backend `211d02be`), na Stage 2.1 (backend `294d3463`) e na issue #13 (backend #282, PR #284).

| Stage do backend | Recurso | Rota real | Diferença para o previsto |
|---|---|---|---|
| issue #319 (pedido #18) | leitura da configuração da escala por todo papel | `GET /scheduling-settings` com `view_schedule_settings` (dono, gerente, RH, funcionário; tenant-wide); `PUT` segue com `manage_schedule_settings` | permissão nova, não `view_schedule`/`view_own_schedule`; o admin só lê no acesso como dono. A SPA calcula a semana e o dia operacional pela configuração real em todo papel e mostra Configurações › Escala em somente leitura a gerente e RH |
| 4.7 | imagem da escala | nenhuma: a folha de impressão da SPA é a entrega | sem imagem gerada no servidor (ADR 4.7.0001 do backend); o e-mail de publicação passa a levar o link `/minha-escala?semana=` |
| 4.6 | notificação de publicação | `notify_on_publish` em `GET`/`PUT /scheduling-settings` | obrigatório no `PUT` (`StrictBool`); desligado nos defaults. Ligado no formulário do dono pela issue #319 do frontend |
| issue #258 (pedidos #1 e #2) | conta e unidades da sessão | `GET /me` → `{user_id, email, role, restaurant \| null, units: [{id, name, timezone}]}` | conta achatada (sem `user`, `tenant_id`, `unit_ids`); unidade sem `restaurant_id`; dono recebe todas do restaurante, escopados os vínculos, admin nenhuma; ordem nome+id; 403 se o tenant do token diverge. Consumido na Stage 2.1: o diretório local de unidades saiu |
| 3.10 | vínculo de login | `POST`/`PUT`/`DELETE /units/{u}/employees/{e}/login-link` | caminho `login-link`; `POST` vincula, `PUT` troca; conta elegível só se alcança a unidade (o mesmo 404 para todo o resto) |
| 3.11 | função por unidade | `GET /job-functions` (já com `all_units`/`unit_ids`), `GET /units/{u}/job-functions`, `PUT /job-functions/{id}/units`, `unit_ids` na criação | sem `?include=units`; criar sem `unit_ids` exige `manage_tenant`; renomear/apagar exigem alcance (ADR 0.0.0023) |
| 4.4 | fuso da unidade | `timezone` em `CreateUnitRequest`/`UnitResponse` | só na criação; sem edição (#12) |
| 4.5 | escala | `POST/GET /units/{u}/schedules`, `…/{id}`, `…/{id}/evaluations`, `…/{id}/publications`, `GET /units/{u}/calendar`, `GET /units/{u}/my-schedule` | faixa sem `time_range`; violação com `key`; bloqueio/aviso sem aceite em **422**; códigos `schedule_*`; minha escala por unidade |
| issue #282 (ADR 0.0.0028) | acesso do admin a um restaurante como dono (issue #13 do frontend) | `GET /platform/restaurants` → `[{id, name, units: [{id, name, timezone}]}]`; `POST /auth/impersonation` `{restaurant_id}` → par de tokens do login; `impersonated_by: {user_id, email} \| null` sempre presente no `GET /me`; sair = `POST /auth/logout` com o refresh de acesso | 401 se a sessão de admin de origem não está viva; a sessão de acesso expira no máximo com a de origem (teto mantido na rotação); reapresentar o refresh de acesso revogado é reuso e derruba todas as sessões do admin, então a SPA o descarta já no logout, sob o lock do refresh; no `/me` de acesso, `user_id`/`email` são os do admin e "minha escala" vem vazia (o item sai do menu) |

## Contratos previstos que a SPA ainda consome (forma inferida)

Cada um está tipado em `src/shared/api/planned.ts` e servido pelo mock. Quando a Stage do backend fechar a
forma, o diff do `openapi.snapshot.json` mostra o que ajustar.

| Stage do backend | Recurso | Rotas assumidas |
|---|---|---|
| 5.2 | auto-preenchimento | `POST /units/{u}/schedules/{id}/autofill-preview` |
| 7.x | ponto | `POST /units/{u}/time-records/sync`, `GET /units/{u}/attendance`, `GET/PUT /timeclock-settings` |
| 8.2 | hub | `GET /hub/overview?unit_id=<id>|general` |
| 6.3 | healthcheck | `GET /health` |

## Pontos em que a SPA depende de uma decisão do backend ainda aberta

- **Literais de status do ponto** (assumidos `on_time | late | absent | unscheduled | early_leave | pending`).

Decididos pela 4.5 e já seguidos pela SPA: discriminador `op`; faixas 404/409/422 com `code` (bloqueio e
aviso sem aceite em 422); "minha escala" por unidade.
