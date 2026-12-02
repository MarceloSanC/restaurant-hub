---
title: Pedidos ao backend — lacunas da API encontradas ao construir a SPA
description: O que o frontend precisa e o backend ainda não expõe nem tem Stage prevista, em ordem de impacto no piloto
when-use: Ao planejar Stages do backend; ao abrir issue no restaurant-hub; ao remover uma ponte local do frontend
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-02
---

# Pedidos ao backend

Levantados na Stage 1.1 do frontend contra `restaurant-hub @ df6147c` (catálogo em
`docs/stages/1.1-spa-v1/survey-backend.md` §A.9 e §D.15) e revistos na Stage 3.1 contra `211d02be`
(validação em modo live, `stages/3.1-backend-live-contract/technical.md` §3). Cada item diz o que a SPA faz
hoje no lugar. **Nenhum virou issue no repositório do backend ainda** — abrir é decisão do sponsor (o #1 e o
#17 já têm dono lá: a issue #258 do backend).

| # | Pedido | Por que | O que a SPA faz hoje | Sai quando |
|---|---|---|---|---|
| 1 | **`GET /me`** → usuário, restaurante e **unidades visíveis** (com nome) | O JWT traz papel e tenant, mas não unidades; toda rota de equipe/escala é por `unit_id`. Sem isto o usuário não chega às telas da unidade. **Ficou mais urgente com a 4.5:** "minha escala" é por unidade (D-OWN) e o funcionário só a vê se o navegador conhece a unidade dele (backend #258) | modo live: diretório local de unidades (ADR 0.0.0007), por restaurante — escopados veem unidades em que não atuam (403 ao usar) e outro dispositivo recomeça vazio | a rota existir → remover `unit-directory.ts` |
| 2 | **Listar unidades do restaurante** (pode ser o mesmo `GET /me` para o dono) | Dono cria unidade e não consegue listá-las | idem #1 | idem |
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
| 15 | **Calendário fotografado na resposta da escala** (`week_start`, `day_cutoff` em `ScheduleResponse`) | A escala mantém o calendário em que nasceu; o formulário de turno precisa do corte DAQUELA escala para prever o dia operacional | usa o calendário do restaurante — hoje o default (segunda, 05:00), porque a leitura da configuração é da 4.8; o servidor continua decidindo o dia |
| 16 | **Leitura da trilha de alterações** da escala (autor, instante, versão) | A trilha é gravada (ADR 4.3.0004 do backend), mas não há use case de leitura (a 4.5 a declarou fora do escopo) | rota só do mock (`GET …/schedules/{id}/changes`, `PLANNED.scheduleChanges`); no modo live o bloco "última alteração" não aparece |
| 17 | **"Minha escala" dizer se o login está vinculado** a algum cadastro | Resposta vazia não distingue "sem turnos no período" de "login sem cadastro"; com a rota por unidade, também não diz em quais unidades o login tem cadastro | infere pelo papel; compõe as unidades conhecidas e ignora as que respondem 403 (backend #258) |
| 18 | **Ler a configuração de escala** (calendário) com `view_schedule` ou `view_own_schedule` | Sem ela a SPA não sabe o início de semana nem o corte do restaurante e calcula "hoje" e a semana pelo default | `GET /scheduling-settings` previsto (4.8); recua ao default do backend |

## Atendidos (fechados na Stage 3.1 do frontend, backend `211d02be`)

| Stage do backend | Recurso | Rota real | Diferença para o previsto |
|---|---|---|---|
| 3.10 | vínculo de login | `POST`/`PUT`/`DELETE /units/{u}/employees/{e}/login-link` | caminho `login-link`; `POST` vincula, `PUT` troca; conta elegível só se alcança a unidade (o mesmo 404 para todo o resto) |
| 3.11 | função por unidade | `GET /job-functions` (já com `all_units`/`unit_ids`), `GET /units/{u}/job-functions`, `PUT /job-functions/{id}/units`, `unit_ids` na criação | sem `?include=units`; criar sem `unit_ids` exige `manage_tenant`; renomear/apagar exigem alcance (ADR 0.0.0023) |
| 4.4 | fuso da unidade | `timezone` em `CreateUnitRequest`/`UnitResponse` | só na criação; sem edição (#12) |
| 4.5 | escala | `POST/GET /units/{u}/schedules`, `…/{id}`, `…/{id}/evaluations`, `…/{id}/publications`, `GET /units/{u}/calendar`, `GET /units/{u}/my-schedule` | faixa sem `time_range`; violação com `key`; bloqueio/aviso sem aceite em **422**; códigos `schedule_*`; minha escala por unidade |

## Contratos previstos que a SPA ainda consome (forma inferida)

Cada um está tipado em `src/shared/api/planned.ts` e servido pelo mock. Quando a Stage do backend fechar a
forma, o diff do `openapi.snapshot.json` mostra o que ajustar.

| Stage do backend | Recurso | Rotas assumidas |
|---|---|---|
| 4.6 + 4.8 | configuração de escala | `GET/PUT /scheduling-settings` (calendário, validações, `notify_on_publish`, versão) |
| 4.7 | imagem da escala | a SPA já imprime pelo navegador; falta a imagem gerada no servidor |
| 5.2 | auto-preenchimento | `POST /units/{u}/schedules/{id}/autofill-preview` |
| 7.x | ponto | `POST /units/{u}/time-records/sync`, `GET /units/{u}/attendance`, `GET/PUT /timeclock-settings` |
| 8.2 | hub | `GET /hub/overview?unit_id=<id>|general` |
| 6.3 | healthcheck | `GET /health` |

## Pontos em que a SPA depende de uma decisão do backend ainda aberta

- **Quem lê a configuração de escala** (4.8; a SPA assume `view_schedule`, ver #18). Quem a edita foi
  decidido na 4.5: `manage_schedule_settings`, só o dono.
- **Literais de status do ponto** (assumidos `on_time | late | absent | unscheduled | early_leave | pending`).

Decididos pela 4.5 e já seguidos pela SPA: discriminador `op`; faixas 404/409/422 com `code` (bloqueio e
aviso sem aceite em 422); "minha escala" por unidade.
