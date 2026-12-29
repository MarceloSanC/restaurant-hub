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
| 5 | **Listar restaurantes** (admin da plataforma) | Admin provisiona e não vê o que existe; "convidar dono extra" exige o id | lista da sessão atual + campo para informar o id | `GET /restaurants` |
| 6 | **Refresh token em cookie httpOnly + SameSite** (ou equivalente) | O refresh vai no corpo JSON e a SPA precisa guardá-lo em storage legível por script — não atende plenamente o ASVS 4.0.3 V3.2.3 | localStorage com mitigação (ADR 0.0.0006) | o backend oferecer transporte por cookie |
| 7 | **Política de senha no servidor** | Hoje aceita senha vazia; a SPA impõe 12 caracteres (ASVS V2.1.1), mas outro cliente não | validação só no cliente (ADR 0.0.0002) | validação no use case de definir senha |
| 10 | **`GET` de um funcionário por id** | A tela de detalhe lê a lista inteira da unidade (com desligados) para achar um | lê da listagem em cache | rota de leitura |
| 11 | **Reemitir o link entregue em mãos** | O `setup_link` sai uma vez; quem não tem e-mail e perde o link fica sem caminho | a tela avisa que não dá para mostrar de novo | rota de reemissão (gatilho da issue #82) |
| 12 | **Renomear unidade** (a troca do fuso foi atendida, ver abaixo) | O `PATCH` da unidade só aceita `timezone`; o ADR 0.0.0032 do backend prevê um campo `name` opcional no mesmo corpo | nada: a tela só oferece trocar o fuso | campo `name` no `PATCH /restaurants/{r}/units/{u}` |
| 13 | **Erro de validação que diga o campo** (ou catálogo de códigos estável) | O 422 de schema é constante; a SPA duplica as regras para apontar o campo | validação espelhada no cliente | decisão do backend (o corpo é uma constante em `error_handlers.py` › `_VALIDATION_422_BODY`) |
| 14 | **Limites de tamanho** em nomes e listas | Nome de 5 MiB é aceito; alguns extremos dão 500 (auditoria de 2026-09-28); o nome do insumo também não tem teto | tetos no cliente (nome ≤ 120, horas ≤ 80) | validação no domínio |
| 19 | **Quem lançou, com nome**, no histórico do estoque | `recorded_by` é só o id da conta, e o `GET /users` do gerente não traz a do dono: o gerente vê o lançamento do dono sem saber de quem é | resolve o id pelo `GET /users`; sem a conta, escreve "Conta fora do seu acesso" | nome ou e-mail do autor em `GET …/stock/{i}/entries` |
| 20 | **Chave de idempotência na entrada e na perda** | As duas somam a cada envio; se a resposta se perde, repetir pode lançar em dobro (limite declarado no ADR 9.2.0001 do backend) | avisa para conferir o saldo e o histórico antes de repetir, e relê os dois | id do lançamento gerado pelo cliente, aceito no `POST` |
| 21 | **Quem lançou o pedido da mesa, com nome** | `author_id` é só o id da conta, e a funcionária não lê `GET /users` | escreve "Lançado por você" ou "Lançado pela equipe" | nome do autor em `TableOrderResponse` |
| 22 | **Chave de idempotência no pedido da equipe** | Se a resposta se perde, repetir lança em dobro na cozinha; a rota do cliente (11.4) já aceita a chave, a da equipe não | não repete sozinha: relê a mesa, mostra o que já foi lançado e pede para conferir antes de enviar de novo | a mesma chave da 11.4 em `POST …/table-services/{s}/orders` |

## Pedidos da escala (descobertos no editor; a 4.5 fechou sem atendê-los)

| # | Pedido | Por que | O que a SPA faz hoje |
|---|---|---|---|
| 15 | **Calendário fotografado na resposta da escala** (`week_start`, `day_cutoff` em `ScheduleResponse`) | A escala mantém o calendário em que nasceu; o formulário de turno precisa do corte DAQUELA escala para prever o dia operacional | usa o calendário do restaurante, lido por todo papel (#18 atendido); o servidor continua decidindo o dia |
| 16 | **Leitura da trilha de alterações** da escala (autor, instante, versão) | A trilha é gravada (ADR 4.3.0004 do backend), mas não há use case de leitura (a 4.5 a declarou fora do escopo) | rota só do mock (`GET …/schedules/{id}/changes`, `PLANNED.scheduleChanges`); no modo live o bloco "última alteração" não aparece |
| 17 | **"Minha escala" dizer se o login está vinculado** a algum cadastro | Resposta vazia não distingue "sem turnos no período" de "login sem cadastro"; com a rota por unidade, também não diz em quais unidades o login tem cadastro (o `GET /me` diz onde o login **enxerga**, não onde tem cadastro — ADR 0.0.0026 do backend) | infere pelo papel; compõe uma chamada por unidade do `GET /me` (backend #272 cobre a rota composta) |

## Atendidos

Fechados na Stage 3.1 do frontend (backend `211d02be`), na Stage 2.1 (backend `294d3463`) e nas issues #13 (backend #282, PR #284), #342, #361, #365 e #391.

| Stage do backend | Recurso | Rota real | Diferença para o previsto |
|---|---|---|---|
| 11.1 e 11.2 | mesas, atendimento e cozinha | `GET`/`POST /units/{u}/tables`, `PATCH …/tables/{t}`, `POST …/tables/{t}/code`, `POST …/tables/{t}/services`, `GET /units/{u}/table-services/{s}`, `POST …/{s}/close` e `…/{s}/orders`, `GET /units/{u}/kitchen-queue`, `PATCH /units/{u}/orders/{o}` | não havia contrato previsto; `operate_ordering` (dono, gerente, RH, funcionário), e cadastrar mesa ou trocar o código é `manage_tables` (dono e gerente); mesa já aberta é 409 `table_already_open`; mudar pedido leva `expected_version`; encerrar com pendência é 409. **A 11.4 tira `name` e `unit_price` do item lançado**: a SPA já manda sem eles e só repete com eles se o servidor for anterior (`placeOrder`, em `features/table-orders/api.ts`). Consumido na issue #391 |
| 11.3 | cardápio da unidade (leitura) | `GET /units/{u}/menu` com `operate_menu` | a tela lê o cardápio para lançar pedido; montar o cardápio (preço, grupo, esgotado) é da Stage 11.2 do frontend. Consumido na issue #391 |
| 13.6 (parte) | módulos ligados | `GET /module-settings` (todo papel do restaurante) e `PUT` `{modules, expected_version}` (dono) | a SPA lê do servidor só "Pedidos em mesa"; os demais seguem no navegador até a Stage 13.3 do frontend. Consumido na issue #391 |
| 9.2 | estoque de insumos | `GET /units/{u}/stock`, `GET …/stock/{i}/entries?before&limit`, `POST …/stock/{i}/receipts`, `…/losses`, `…/counts` e `…/reversals`, `POST`/`DELETE /units/{u}/ingredients[/{i}]` com `manage_stock`; `PATCH /ingredients/{i}` com `manage_tenant` | não havia contrato previsto; quantidade é texto decimal com ponto, na escala da medida; saldo negativo é aceito; estorno só depois da última contagem; apagar só sem lançamento em nenhuma unidade. Consumido na issue #365 |
| 9.1 | produtos vendidos | `GET /products?limit&offset&include_inactive`, `POST /products`, `PUT /products/{p}` com `manage_products` | não havia contrato previsto; sem rota por id nem de apagar (desativar é o `PUT` com `active: false`); `expected_version` velho é 409 `product_version_conflict`; o desativado continua dono do `pos_code`. Consumido na issue #365 |
| 5.2 | auto-preenchimento | `POST /units/{u}/schedules/{id}/autofill-preview` `{expected_version}` com `manage_schedule` → `{operations, unfilled, fairness}`; aplicar é o `POST …/publications` de sempre, com as operações como vieram | motivo da vaga é `no_active_holder` ou `holders_impeded`, com os impedimentos de cada pessoa em `impediments`; versão velha é 409 `schedule_version_conflict`; a proposta pode passar das 500 operações de um lote, e a SPA a aplica em partes (as 500 primeiras; publicadas, uma proposta nova para o resto). Consumido na issue #361 |
| issue #259 (resto do pedido #4) | desativar e reativar conta | `POST /users/{id}/deactivation` e `…/reactivation`, sem corpo, com `deactivate_users` (dono e RH; o admin no acesso como dono) | status `disabled` em `GET /users`; o RH só alcança gerente e funcionário das unidades dele; 409 na própria conta e no último dono com conta ativa; derruba as sessões na hora (ADR 0.0.0036 do backend). Consumido na issue #361 |
| issue #329 | healthcheck | `GET /health` → `{status: ok \| unavailable}` | na raiz, fora de `/api/v1`, sem autenticação; 503 quando o banco não responde. Consumido na issue #361 |
| issue #328 (pedido #3 e parte do #4) | contas do restaurante e edição de acesso | `GET /users` com `view_users` (dono, gerente, RH) → `[{id, email, role, tenant_id, unit_ids, status}]`; `PATCH /users/{id}` `{role?, unit_ids?}` → a conta como ficou | sem `employee_ids`; `disabled` chegou depois, pela issue #259; o dono vê todas as contas, gerente e RH a própria e as que dividem unidade com eles; `unit_ids` substitui a lista e traz também as unidades que quem pede não vê; conta alheia ou inexistente é 403; 409 na própria conta e no último dono com conta ativa; corpo vazio é 422; vale na requisição seguinte, e acesso que diminui derruba as sessões (ADR 0.0.0035 do backend). Consumido na issue #342 |
| issue #236 (parte do pedido #12) | trocar o fuso da unidade | `PATCH /restaurants/{r}/units/{u}` `{timezone}` → `UnitResponse` | caminho sob o restaurante, não `/units/{u}`; só o dono; não renomeia (ADR 0.0.0032 do backend). Consumido na issue #342 |
| issue #329 (pedidos #8 e #9) | `APP_BASE_URL` e CORS | configuração, sem rota | `APP_BASE_URL` já nasce apontando para a SPA local; `CORS_ALLOWED_ORIGINS` lista as origens aceitas, sem credenciais; fora de development/test o boot recusa curinga e endereço sem https (ADR 0.0.0033 do backend). Falta só informar os valores no deploy (Stage 6.2) |
| issue #319 (pedido #18) | leitura da configuração da escala por todo papel | `GET /scheduling-settings` com `view_schedule_settings` (dono, gerente, RH, funcionário; tenant-wide); `PUT` segue com `manage_schedule_settings` | permissão nova, não `view_schedule`/`view_own_schedule`; o admin só lê no acesso como dono. A SPA calcula a semana e o dia operacional pela configuração real em todo papel e mostra Configurações › Escala em somente leitura a gerente e RH |
| 4.7 | imagem da escala | nenhuma: a folha de impressão da SPA é a entrega | sem imagem gerada no servidor (ADR 4.7.0001 do backend); o e-mail de publicação passa a levar o link `/minha-escala?semana=` |
| 4.6 | notificação de publicação | `notify_on_publish` em `GET`/`PUT /scheduling-settings` | obrigatório no `PUT` (`StrictBool`); desligado nos defaults. Ligado no formulário do dono pela issue #319 do frontend |
| issue #258 (pedidos #1 e #2) | conta e unidades da sessão | `GET /me` → `{user_id, email, role, restaurant \| null, units: [{id, name, timezone}]}` | conta achatada (sem `user`, `tenant_id`, `unit_ids`); unidade sem `restaurant_id`; dono recebe todas do restaurante, escopados os vínculos, admin nenhuma; ordem nome+id; 403 se o tenant do token diverge. Consumido na Stage 2.1: o diretório local de unidades saiu |
| 3.10 | vínculo de login | `POST`/`PUT`/`DELETE /units/{u}/employees/{e}/login-link` | caminho `login-link`; `POST` vincula, `PUT` troca; conta elegível só se alcança a unidade (o mesmo 404 para todo o resto) |
| 3.11 | função por unidade | `GET /job-functions` (já com `all_units`/`unit_ids`), `GET /units/{u}/job-functions`, `PUT /job-functions/{id}/units`, `unit_ids` na criação | sem `?include=units`; criar sem `unit_ids` exige `manage_tenant`; renomear/apagar exigem alcance (ADR 0.0.0023) |
| 4.4 | fuso da unidade | `timezone` em `CreateUnitRequest`/`UnitResponse` | só na criação; a troca chegou depois, pela issue #236 |
| 4.5 | escala | `POST/GET /units/{u}/schedules`, `…/{id}`, `…/{id}/evaluations`, `…/{id}/publications`, `GET /units/{u}/calendar`, `GET /units/{u}/my-schedule` | faixa sem `time_range`; violação com `key`; bloqueio/aviso sem aceite em **422**; códigos `schedule_*`; minha escala por unidade |
| issue #282 (ADR 0.0.0028) | acesso do admin a um restaurante como dono (issue #13 do frontend) | `GET /platform/restaurants` → `[{id, name, units: [{id, name, timezone}]}]`; `POST /auth/impersonation` `{restaurant_id}` → par de tokens do login; `impersonated_by: {user_id, email} \| null` sempre presente no `GET /me`; sair = `POST /auth/logout` com o refresh de acesso | 401 se a sessão de admin de origem não está viva; a sessão de acesso expira no máximo com a de origem (teto mantido na rotação); reapresentar o refresh de acesso revogado é reuso e derruba todas as sessões do admin, então a SPA o descarta já no logout, sob o lock do refresh; no `/me` de acesso, `user_id`/`email` são os do admin e "minha escala" vem vazia (o item sai do menu) |

## Endereço do QR code da mesa

`{origem da SPA}/mesa#{código}` (ADR 11.1.0001). O código vai no fragmento, que não chega a servidor nem a
log de acesso; a página do cliente (Stage 11.2 do frontend) o lê e o manda no cabeçalho `Table-Code` das
rotas `/table-ordering`. A origem é a de onde a folha foi aberta, então a impressão sai do endereço
publicado. **Está no papel: mudar o endereço invalida todo QR code já impresso.**

## Contratos previstos que a SPA ainda consome (forma inferida)

Cada um está tipado em `src/shared/api/planned.ts` e servido pelo mock. Quando a Stage do backend fechar a
forma, o diff do `openapi.snapshot.json` mostra o que ajustar.

| Stage do backend | Recurso | Rotas assumidas |
|---|---|---|
| 7.x | ponto | `POST /units/{u}/time-records/sync`, `GET /units/{u}/attendance`, `GET/PUT /timeclock-settings` |
| 8.2 | hub | `GET /hub/overview?unit_id=<id>|general` |

## Pontos em que a SPA depende de uma decisão do backend ainda aberta

- **Literais de status do ponto** (assumidos `on_time | late | absent | unscheduled | early_leave | pending`).

Decididos pela 4.5 e já seguidos pela SPA: discriminador `op`; faixas 404/409/422 com `code` (bloqueio e
aviso sem aceite em 422); "minha escala" por unidade.
