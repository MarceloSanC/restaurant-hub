---
title: Pedidos ao backend — lacunas da API encontradas ao construir a SPA
description: O que o frontend precisa e o backend ainda não expõe nem tem Stage prevista, em ordem de impacto no piloto
when-use: Ao planejar Stages do backend; ao abrir issue no restaurant-hub; ao remover uma ponte local do frontend
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-29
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
| 6 | **Refresh token em cookie httpOnly + SameSite** (ou equivalente) | O refresh vai no corpo JSON e a SPA precisa guardá-lo em storage legível por script — não atende plenamente o ASVS 4.0.3 V3.2.3 | localStorage com mitigação (ADR 0.0.0006) | o backend oferecer transporte por cookie |
| 10 | **`GET` de um funcionário por id** | A tela de detalhe lê a lista inteira da unidade (com desligados) para achar um | lê da listagem em cache | rota de leitura |
| 13 | **Erro de validação que diga o campo** (ou catálogo de códigos estável) | O 422 de schema é constante; a SPA duplica as regras para apontar o campo | validação espelhada no cliente | decisão do backend (o corpo é uma constante em `error_handlers.py` › `_VALIDATION_422_BODY`) |
| 21 | **CNPJ da unidade (ou do restaurante)**, comparado com o destinatário da nota de compra | O sistema não guarda o CNPJ, então o servidor aceita a nota emitida para outra empresa (limite declarado no ADR 9.3.0001 do backend, §4) | mostra na conferência para quem a nota foi emitida, lido do XML no navegador, e pede que a pessoa confira | campo de CNPJ no cadastro e recusa própria na prévia e na entrada |
| 450a | **`depleted_by_name` em `GET /units/{u}/sales-depletions/{day}`**, ao lado de `depleted_by` | A baixa da venda ficou fora das leituras com nome da issue #437: a resposta traz só o id de quem baixou | procura a conta no `GET /users` (`useAuthorName`) e mostra o nome, ou o e-mail de quem não tem nome; o gerente lê “Conta fora do seu acesso” quando foi o dono |

## Pedidos da escala (descobertos no editor; a 4.5 fechou sem atendê-los)

| # | Pedido | Por que | O que a SPA faz hoje |
|---|---|---|---|
| 15 | **Calendário fotografado na resposta da escala** (`week_start`, `day_cutoff` em `ScheduleResponse`) | A escala mantém o calendário em que nasceu; o formulário de turno precisa do corte DAQUELA escala para prever o dia operacional | usa o calendário do restaurante, lido por todo papel (#18 atendido); o servidor continua decidindo o dia |
| 16 | **Leitura da trilha de alterações** da escala (autor, instante, versão) | A trilha é gravada (ADR 4.3.0004 do backend), mas não há use case de leitura (a 4.5 a declarou fora do escopo) | rota só do mock (`GET …/schedules/{id}/changes`, `PLANNED.scheduleChanges`); no modo live o bloco "última alteração" não aparece |
| 17 | **"Minha escala" dizer se o login está vinculado** a algum cadastro | Resposta vazia não distingue "sem turnos no período" de "login sem cadastro"; com a rota por unidade, também não diz em quais unidades o login tem cadastro (o `GET /me` diz onde o login **enxerga**, não onde tem cadastro — ADR 0.0.0026 do backend) | infere pelo papel; compõe uma chamada por unidade do `GET /me` (backend #272 cobre a rota composta) |

## Atendidos

Fechados na Stage 3.1 do frontend (backend `211d02be`), na Stage 2.1 (backend `294d3463`) e nas issues #13 (backend #282, PR #284), #342, #361, #365, #389, #391, #402, #420, #438, #450, #451 e #453.

| Stage do backend | Recurso | Rota real | Diferença para o previsto |
|---|---|---|---|
| issue #451 (pedido #5) | restaurantes da plataforma com os donos | `GET /platform/restaurants` ganhou `owners`: `{id, email, name, status}` | rota da #282, não `GET /restaurants`; só o admin da plataforma; donos em ordem de e-mail. Saiu a lista da sessão |
| issue #451 (issue #172) | corrigir o e-mail do dono convidado | `PATCH /restaurants/{r}/owners/{u}` `{email}` → `UserResponse` | só `manage_platform` e só conta sem senha (409 com senha, desativada ou e-mail de outra conta); o convite anterior para de valer; o mesmo endereço reenvia; 500 `internal_error` quer dizer gravado sem e-mail enviado, e repetir reenvia (ADR 0.0.0040 do backend) |
| issue #451 (pedido #11) | novo link entregue em mãos | `POST /users/{u}/setup-link` → `{setup_link}` | pela conta, não pelo funcionário; quem poderia criar a conta como ela está; 409 se já tem senha ou está desativada; o admin que entrou como dono recebe 403 no link de um dono; `no-store` |
| issue #451 (pedido #12) | renomear unidade | `PATCH /restaurants/{r}/units/{u}` `{name?, timezone?}` → `UnitResponse` | ao menos um dos dois (422); só o dono |
| issue #451 (pedido #14) | tetos de tamanho | todo texto e toda lista de pedido, em toda rota | nome de até 120 caracteres (422 com a frase do domínio); horas semanais até 168 (o cliente segue em 80); identificador até 200 e lista até 1000 (422 de schema). O que já estava gravado continua legível (ADR 0.0.0041 do backend) |
| issue #453 (pedido 444a) | se os pedidos de mesa vão sozinhos ao caixa | `GET /units/{u}/till-sending` → `{sends_orders}`, com `operate_ordering` | rota à parte, para a lista do caixa não mudar de forma; usa o critério do lançamento do pedido; `false` não diz por quê: a ligação com o PDV segue só do dono. Consumido na mesma issue |
| issue #437 (pedidos #19, #23 e #26) | nome de quem lançou | `recorded_by_name` em `GET /units/{u}/stock/{i}/entries`; `received_by_name` e `reversed_by_name` em `GET /units/{u}/invoices`; `author_name` nos pedidos de `GET /units/{u}/table-services/{s}` e `GET /units/{u}/kitchen-queue`; `imported_by_name` em `GET /units/{u}/sales/days/{day}` | ao lado do id, e só nas leituras: a resposta da escrita não o traz; nulo quando a conta não tem nome (as anteriores à issue) ou é do admin da plataforma; é o nome de hoje, também nos lançamentos antigos. Consumido na issue #450; sem nome, a tela diz “Nome não informado” (no pedido, “pela equipe”) |
| issue #437 | nome na conta | `name` em `GET /me`, `GET /users` e na criação; `PUT /me/name` com `{"name": …}` responde 204 | opcional em toda parte, até 120 caracteres; `null` apaga; só a própria pessoa edita, e quem entra como dono edita a própria conta; o cadastro público e o login de funcionário já o preenchem. Consumido na issue #450, menos no convite do dono pela plataforma, que ainda não o pergunta |
| issue #437 (pedido 409a) | chave do envio ao criar entrega e entregador | `POST /units/{u}/deliveries` e `POST /units/{u}/couriers` com `request_id` | opcional, um UUID sorteado por envio; a repetição é 201 com o que já foi criado, como está agora; com outro conteúdo é 409 `delivery_request_reused` ou `courier_request_reused`, enquanto o registro não mudou; o `PUT` não a aceita. Consumido na issue #450 |
| issue #445 | item da nota que não é estoque | `PUT /units/{u}/supplier-items/not-stock` com `not_stock`, `not_stock` em cada item da prévia e `not_stock_items` na nota recebida, com `manage_stock` | não havia pedido; a marca tem o alcance da ligação, e uma substitui a outra; `not_stock: false` tira só a marca, e o item volta a pender; o item marcado não trava a nota nem lança; a nota só com itens marcados entra sem lançar nada. Consumido na mesma issue |
| issue #425 (pedido #25) | cadastro público aberto e versão dos termos | `GET /signups/availability`, sem login → `{is_open, terms_version}` | responde também com o cadastro desligado, e aí `terms_version` é `null`. Consumido na issue #438: saiu a `VITE_SIGNUP_TERMS_VERSION` |
| issue #425 (pedido #7) | política de senha e limite de tentativas | senha nova de 12 a 128 caracteres em `POST /auth/password` e `POST /users`; 429 em `POST /auth/login` e `POST /auth/password-reset-requests` | fora do tamanho é 422 `identity_error` com a frase, antes de o link ser lido; conta caracteres, não unidades UTF-16; o 429 traz `Retry-After` em segundos, que o CORS expõe à SPA de outra origem (pedido #438a). Consumido na issue #438 |
| issue #426 (pedido #20) | chave do envio na entrada e na perda | `POST /units/{u}/stock/{i}/receipts` e `…/losses` com `request_id` | campo opcional do corpo, um UUID sorteado por envio, e não o id do lançamento; a repetição é 201 com o lançamento já gravado, e não avisa de novo do ponto de reposição; a mesma chave com outro tipo, quantidade ou observação é 409 `entry_request_reused`; sem a chave, cada envio lança. Consumido na issue #438; a contagem e o estorno seguem sem chave |
| issue #426 (pedido #24) | chave do envio no pedido da equipe | `POST /units/{u}/table-services/{s}/orders` com `request_id` | opcional; a regra da 11.4: a repetição é 201 com o pedido como está agora, também com o produto esgotado ou a conta encerrada; com outros itens é 409 `order_request_reused`. Consumido na issue #438 |
| issue #426 (pedido #22) | motivo da nota recusada | `reason` no 422 `invoice_not_accepted` da prévia e da entrada | o `code` não mudou, o motivo vem ao lado: `unsupported_layout`, `consumer_receipt`, `other_document`, `test_environment`, `canceled`, `not_authorized`, `complement`, `adjustment`, `return`, `other_purpose`, `inbound`. Arquivo que não é a nota segue `unreadable_invoice`, sem motivo. Consumido na issue #438; o XML só é lido no navegador para mostrar o destinatário (#21) |
| 9.7 | ponto de reposição e aviso | `GET /units/{u}/reorder-points`, `PUT`/`DELETE /units/{u}/stock/{i}/reorder-point`, `GET`/`PUT /units/{u}/stock-alert`, todos com `manage_stock` | não havia contrato previsto; zero vale como ponto; a lista vem na ordem do cadastro, e a SPA põe na frente o que está mais longe do ponto, em proporção a ele; o aviso é de quem pergunta, nesta unidade. Consumido na issue #408 |
| 9.6 | baixa da venda do dia | `GET`/`PUT /units/{u}/sales-depletions/{day}` com `manage_stock` | não havia contrato previsto; o `GET` é a prévia e não grava; o `PUT` baixa ou refaz, e repetir não soma; dia que ninguém importou é 404 `sales_day_not_imported`, e o importado sem venda responde com as listas vazias; o lançamento `sale` traz `sales_day` e não se estorna sozinho (409 `entry_belongs_to_sales_day`). Consumido na issue #408 |
| 12.2 a 12.4 | entregadores, entregas, saídas e link do entregador | `GET`/`POST /units/{u}/couriers`, `PUT …/couriers/{c}`; `GET`/`POST /units/{u}/deliveries`, `PUT …/deliveries/{d}`, `POST …/completion` e `…/failure`; `GET`/`POST /units/{u}/runs`, `GET`/`PUT …/runs/{r}`, `POST …/departure`, `…/cancellation` e `…/stops/{d}/completion` e `…/failure`; `GET`/`POST`/`DELETE …/runs/{r}/courier-link`; tudo com `manage_deliveries` (dono e gerente) | não havia contrato previsto; `day` é o dia de criação no fuso da unidade, e a lista de hoje traz em `open_from_previous_days` o que ainda está aberto de antes (issue #440); o `PUT` da saída leva o entregador e a lista inteira, com a versão de cada entrega; versão velha é 409; o desfecho pela parada não leva versão e a já marcada é 409 `stop_already_settled`; `courier_token` só sai ao gerar, e o endereço é `{origem}/entrega#{código}`. A SPA não usa `POST …/deliveries/{d}/dispatch`: saída de uma entrega é uma saída como as outras. Consumido na issue #409 |
| 9.5 | ficha técnica | `GET`/`PUT /products/{p}/recipe` e `GET /products-without-recipe` com `manage_products` | não havia contrato previsto; versão 0 é "nunca gravada"; `expected_version` velho é 409 `recipe_version_conflict`; o `PUT` leva a ficha inteira, e a vazia volta para os sem ficha; insumo em ficha não se apaga (409 `ingredient_in_recipe`, com os produtos). Consumido na issue #389 |
| 9.3 e 9.4 | nota de compra | `POST /units/{u}/invoices/preview` e `POST /units/{u}/invoices` com o XML no corpo (`application/xml`, até 1 MiB), `GET …/invoices?before&limit`, `POST …/invoices/{n}/reversals`, `PUT /units/{u}/supplier-items`, todos com `manage_stock` | não havia contrato previsto; nada fica guardado entre a prévia e a entrada; a ligação item → insumo é por unidade; a nota entra uma vez no restaurante inteiro, e a estornada pode entrar de novo; cancelamento posterior na SEFAZ não chega ao sistema. Consumido na issue #389 |
| 11.1 e 11.2 | mesas, atendimento e cozinha | `GET`/`POST /units/{u}/tables`, `PATCH …/tables/{t}`, `POST …/tables/{t}/code`, `POST …/tables/{t}/services`, `GET /units/{u}/table-services/{s}`, `POST …/{s}/close` e `…/{s}/orders`, `GET /units/{u}/kitchen-queue`, `PATCH /units/{u}/orders/{o}` | não havia contrato previsto; `operate_ordering` (dono, gerente, RH, funcionário), e cadastrar mesa ou trocar o código é `manage_tables` (dono e gerente); mesa já aberta é 409 `table_already_open`; mudar pedido leva `expected_version`; encerrar com pendência é 409. o item lançado leva só produto, quantidade e observação (nome e preço são do servidor desde a 11.4). Consumido na issue #391 |
| 11.5 | lista do caixa | `GET /units/{u}/till-orders`; `POST …/till-orders/{o}/hold`, `…/settle` e `…/resend`, todos com `operate_ordering` | não havia contrato previsto; `task` diz o que falta e é nulo no que só espera; `hold` vem antes de digitar e `resend` depois de olhar o caixa; toda ação leva `expected_version`, e a que chegou tarde é 409 `till_submission_conflict`, `till_task_changed`, `till_hold_refused` ou `till_resend_refused`; se o envio está ligado, quem diz é `till-sending` (issue #453). Consumido na issue #444 |
| 11.4 | o cliente na mesa, sem login | `GET /table-ordering/menu`, `GET`/`POST /table-ordering/orders`, com o código no cabeçalho `Table-Code` | não havia contrato previsto; todo código que não abre nada é o mesmo 404 `table_not_available`; o pedido leva `visit_id` (o atendimento aberto) e `request_id` (UUID do aparelho), e a chave repetida devolve o pedido já feito; 409 `table_service_closed`, `table_ordering_paused` e `order_request_reused`; 429 por mesa e por endereço. Consumido na issue #420 |
| 11.3 | cardápio | `GET /units/{u}/menu` e `PUT …/menu/{p}/sold-out` com `operate_menu`; `GET /menu/items` e `PUT /menu/items/{p}` com `manage_products` | não havia contrato previsto; preço, descrição, ordem e presença valem em todas as unidades, e o esgotado, em uma; versão 0 é "nunca gravado", e a velha é 409 `menu_item_version_conflict`; nome e grupo são do cadastro de produtos. Leitura consumida na issue #391; edição e esgotado, na #420 |
| 13.5 | cadastro público | `POST /signups` → 202 sem corpo; `POST /signups/confirmations` `{token}` → `{setup_link}`; sem credencial | não havia contrato previsto; com `SIGNUP_ENABLED=false` as rotas não existem (404 sem `type`) e a SPA explica; a resposta é a mesma com ou sem conta; 429 `too_many_signups` pede uma hora; o link do e-mail abre `/confirmar-cadastro?token=`, que pede um clique. Consumido na Stage 13.2 (issue #401) |
| 13.2 a 13.4 | assinatura, cobrança e só consulta | `GET /subscription` e `POST /subscription/charges` com `manage_tenant`; `GET /platform/subscriptions` e `PUT …/{tenant}/payments/{período}` com `manage_platform` | não havia contrato previsto; valores são texto decimal; `read_only*` só vêm preenchidos com `BILLING_BLOCKS_WRITES`; a gravação do restaurante que só consulta é 403 `billing_error` com `code: subscription_read_only`, para todo papel, e a SPA a distingue da falta de permissão. Consumido na Stage 13.1 (issue #401) |
| 13.6 | módulos ligados do restaurante | `GET /module-settings` (todo papel do restaurante) → `{modules, version}`; `PUT` `{modules, expected_version}` com `manage_tenant` | não havia contrato previsto; o módulo de mesas é `ordering` na API e `table-orders` na SPA; a gravação leva todos os módulos; versão velha é 409 e lista diferente da do produto é 422, os dois `identity_error` sem `code`. Consumido na Stage 13.3 (issue #401) |
| 10.3 | ligação com o Eyemobile | `GET /pos/connection`, `PUT`/`DELETE /pos/connection/credentials`, `GET /pos/shops`, `PUT`/`DELETE /units/{u}/pos-shop` com `manage_pos_connection` (dono); `POST /units/{u}/sales/syncs` `{first_day, last_day}` com `manage_sales` | não havia contrato previsto; a chave nunca volta, só `connected` e `saved_at`; gravar não testa a chave, quem a testa é a leitura das lojas; a sincronização vai até 7 dias e até hoje, e uma falha não grava dia nenhum; `kept_days` são os dias em que ficou o arquivo; o PDV responde 409, 502 e 503 com a causa no `code`, e o gerente não lê a ligação: sabe dela pelo 409. Consumido na issue #402 |
| 10.1 | venda por dia | `GET /units/{u}/sales?month=AAAA-MM`, `GET …/sales/days/{day}`, `POST …/sales/imports` com `manage_sales` (dono e gerente) | não havia contrato previsto; o corpo da importação é o próprio CSV (`text/csv`), não um formulário; o arquivo entra inteiro ou é recusado com `problems` (linha, coluna, motivo; até 50) e `problem_count`; cada dia do arquivo substitui o que havia; a resposta diz `replaced`, mas não o total anterior, que a SPA lê antes de enviar; dia sem importação não vem na lista e é 404 `sales_day_not_found`. Consumido na issue #402 |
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
log de acesso; a página do cliente (`features/table-page`) o lê e o manda no cabeçalho `Table-Code` das
rotas `/table-ordering`. A origem é a de onde a folha foi aberta, então a impressão sai do endereço
publicado. **Está no papel: mudar o endereço invalida todo QR code já impresso.**

## Contratos previstos que a SPA ainda consome (forma inferida)

Cada um está tipado em `src/shared/api/planned.ts` e servido pelo mock. Quando a Stage do backend fechar a
forma, o diff do `openapi.snapshot.json` mostra o que ajustar.

| Stage do backend | Recurso | Rotas assumidas |
|---|---|---|
| 7.5 | ponto | **já entregue** (issue #373), com diferenças: ver "Ponto: do contrato previsto ao real". Consumido na issue #421 |
| 8.2 | hub | **já entregue** (issue #399), com diferenças: ver "Hub: do contrato previsto ao real". Consumido na issue #421 |

## Ponto: do contrato previsto ao real

A Stage 7.5 do backend (issue #373, ADRs 7.5.0001 e 7.5.0002 de lá) entregou as rotas, e a issue #421 levou
a tela, o hub e o mock para elas. A coluna da esquerda fica como registro. Caminhos sob `/api/v1`.

| Rota | Quem | O que muda para a SPA |
|---|---|---|
| `POST /units/{u}/time-records/sync` | dono, gerente, RH | agora com corpo `{source_id}` (vem de `sources` no relatório) e **uma página por chamada**: repetir enquanto `has_more`. Resposta: `{source_id, imported_records, conflicts, issues: [{reason, count}], has_more, covered_until, last_sync_at}` |
| `GET /units/{u}/attendance?first_day&last_day[&employee_id]` | dono, gerente, RH | até 42 dias. A linha mantém os nomes previstos; ver a tabela seguinte |
| `GET /units/{u}/clock-people[?include_never_punched=true]` | dono, gerente, RH; com o parâmetro, só o dono | **nova**, para a tela de vínculo: `{people: [{person_ref, name, registration, employee_id, has_punched}], without_document}`. Sem vínculo = `employee_id` nulo. Lê o relógio na hora, então pode falhar com 502/503 |
| `POST /units/{u}/employees/{e}/clock-link` `{person_ref, before_first_punch?}` | idem | **nova**, 204. Repetir o mesmo par não é erro. `before_first_punch: true` (só o dono) aceita quem nunca marcou o ponto |
| `DELETE /units/{u}/employees/{e}/clock-link` | dono, gerente, RH | **nova**, 204 |
| `GET`/`PUT /timeclock-settings` | **só o dono**, também para ler | só `late_tolerance_minutes` e `early_leave_tolerance_minutes`, padrão 5 e 5. O `PUT` recusa campo a mais (422): tirar `auto_sync` |

| No contrato previsto | No contrato real |
|---|---|
| Seis situações | Sete: entra `incomplete` (batida esquecida; horas nulas). Precisa de rótulo, contagem e filtro |
| `worked_minutes: number` | `number \| null`; nulo = não se sabe, e fica fora das somas. O previsto da linha também sai da base da comparação (`attendance.md` §9.1 do backend) |
| Falta decidida por `last_sync_at` | `covered_until` no relatório e em cada relógio. **Nulo = "não se sabe até quando": não existe falta**, e a tela diz isso em vez de "em dia" |
| `last_sync_at` nulo = nada importado | Continua; é a leitura mais recente entre os relógios da unidade |
| `provider`, `connected`, `device_label` na configuração | Não existem. Os relógios vêm em `sources: [{source_id, name, last_sync_at, covered_until}]` do relatório; lista vazia = unidade sem relógio configurado, o que só nós fazemos no servidor |
| `auto_sync` | Não existe: não há sincronização automática (issue #75 do backend) |
| Tolerâncias lidas de `/timeclock-settings` na tela de ponto | Gerente e RH recebem 403 ali. Usar `tolerances`, no próprio relatório |
| Nada sobre quem não está vinculado | `linked: false` na linha (sempre `pending`) e `unidentified: {people, punches}` no relatório |
| Uma situação por linha | Mais `late_minutes` e `early_leave_minutes`, `job_function_id`, e `actual_in_inferred`/`actual_out_inferred` (horário que não veio de batida) |

Erros: `{detail, type: "timeclock_error", code}`; `timeclock_error` é novo em `ServerErrorType`. Em 5xx a
mensagem genérica de `errors.ts` esconde o motivo: a tela decide pelo `code`.

| `code` | Status | O que dizer |
|---|---|---|
| `time_record_source_unavailable` | 503 | O relógio não respondeu; tentar mais tarde. Pode levar 41 s, e o `retry` do React Query nas leituras dobra a espera |
| `time_record_source_credentials_refused` | 502 | O acesso ao RHiD foi recusado; falar com o suporte |
| `time_record_source_unexpected_answer` | 502 | O RHiD respondeu algo que não sabemos ler; falar com o suporte |
| `time_record_source_not_configured` | 404 | Este relógio não está configurado para a unidade |
| `clock_person_already_linked`, `employee_already_linked` | 409 | Uma das pontas já tem vínculo: desfazer antes |
| `clock_person_not_found` | 404 | A pessoa ainda não marcou o ponto nesta unidade |

## Hub: do contrato previsto ao real

A Stage 8.2 do backend (issue #399, ADRs 8.1.0001 e 8.2.0001 de lá) entregou
`GET /hub/overview?unit_id=<id>|general&first_day&last_day`, com `view_hub`: dono, e gerente nas unidades
dele. Até 42 dias. A issue #421 levou a tela, o início e o mock para o contrato real.

| No contrato previsto | No contrato real |
|---|---|
| "Unidade Geral" só para o dono | O gerente também pode pedir `general`: soma só as unidades dele. RH e funcionário recebem 403 |
| Nada sobre quais unidades entraram | `units: [{unit_id, name, timezone, days_without_schedule, has_clock, covered_until, last_sync_at}]`. É o que diz quem entrou na soma e o que falta saber de cada uma |
| `demanded_slots`, `filled_slots: number` | `number \| null`; nulos = dia sem escala, que não é cobertura zero nem 100% |
| `on_demand` com dois números por dia | Três partes que não se repetem: `fixed_minutes`, `extra_period_minutes` (jornada fixa em período que não conta para a carga) e `on_demand_minutes`; nulas no dia sem escala |
| `scheduled_minutes`, `worked_minutes: number` | `number \| null`; nulo = não se sabe |
| Trabalhado contra escalado | Comparar `worked_minutes` com `compared_minutes`, o previsto dos mesmos turnos; `unknown_shifts` diz quantos ficaram fora |
| `contracted_minutes` do período inteiro | Proporcional aos dias **com escala**; nulo para quem é sob demanda |
| — | Na linha da pessoa: `on_demand`, `extra_period_minutes` e `unscheduled_minutes` (trabalho fora da escala, à parte) |
| Seis situações de ponto | Sete, com `incomplete`, como na tela de ponto |

Erros: `{detail, type: "hub_error", code}`, com `invalid_hub_period` e `invalid_identifier`, os dois 422;
`hub_error` é novo em `ServerErrorType`. Unidade sem fuso utilizável sai como `timeclock_error`
`unit_timezone_unavailable` (409).

## Pontos em que a SPA depende de uma decisão do backend ainda aberta

Nenhum hoje.

Decidido pela 7.5: os literais de situação do ponto são `on_time | late | early_leave | absent | incomplete |
unscheduled | pending`.

Decididos pela 4.5 e já seguidos pela SPA: discriminador `op`; faixas 404/409/422 com `code` (bloqueio e
aviso sem aceite em 422); "minha escala" por unidade.
