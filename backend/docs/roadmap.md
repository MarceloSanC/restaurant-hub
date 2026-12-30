---
title: Roadmap — restaurant-hub
description: Divisão do restaurant-hub em Steps (entregas de negócio) e Stages (unidades técnicas atômicas) — do bootstrap ao hub v1, com backlog de módulos futuros
when-use: Consultar antes de iniciar nova Stage; atualizar ao fechar qualquer Stage
keywords: [roadmap, steps, stages, planejamento, escala, saas, restaurantes]
status: in_progress
created_at: 2026-07-10
updated_at: 2026-12-29
last_reviewed_at: 2026-12-29
---

# Roadmap — restaurant-hub

> **Hierarquia (ver [`PIPELINE.md`](./_arquivo/processo/PIPELINE.md) §4):**
> - **Step:** entrega de negócio. Sem restrição arquitetural. Agrupa Stages.
>   Vive apenas neste documento.
> - **Stage:** unidade atômica de ciclo concept→technical→execução. 1 camada
>   do hexagonal **ou** 1 fatia vertical, 1 DoD testável, 1 bounded context,
>   complexidade ≤ M. Tem pasta `docs/stages/N.M-<slug>/` e branch
>   `feat/<num-issue>-<N-M>-<slug>` (ver `CONVENTIONS.md` §4).
> - **Task:** 1 commit. Vive no `technical.md` da Stage.
>
> **Regra de atualização:** ao marcar uma Stage como `done`, atualizar
> `updated_at` e `last_reviewed_at` no mesmo merge (ou em PR de docs
> imediato). Não opcional.
>
> **Escopo deste roadmap:** governa o **repositório backend**. O frontend
> (`restaurant-hub-frontend`) tem roadmap próprio espelhando os mesmos Steps
> de produto (ver ROADMAP-2). Um Step de produto só é `done` quando backend
> **e** frontend correspondentes entregam.

## Visão geral

```mermaid
graph LR
  subgraph Step1[Step 1 — Fundação]
    S11[1.1-bootstrap] --> S12[1.2-ci]
  end
  subgraph Step2[Step 2 — Restaurante e acesso]
    S21[2.1-identity-domain] --> S22[2.2-identity-application]
    S22 --> S23[2.3-identity-persistence]
    S23 --> S24[2.4-identity-http]
    S24 --> S25[2.5-email-invite]
    S26[2.6-identity-unit-of-work]
    S27[2.7-identity-application-authorization]
  end
  subgraph Step3[Step 3 — Equipe]
    S31[3.1-staff-domain] --> S32[3.2-staff-application]
    S32 --> S33[3.3-staff-persistence]
    S33 --> S34[3.4-staff-access-scope]
    S34 --> S36[3.6-staff-http]
    S36 --> S35[3.5-employee-login-link] --> S37[3.7-application-authorization] & S38[3.8-termination-access-scope]
    S36 --> S39[3.9-error-hierarchy]
    S38 --> S310[3.10-login-link-management]
    S37 --> S311[3.11-job-function-unit-enablement]
    S39 --> S311
  end
  subgraph Step4[Step 4 — Escala manual]
    S41[4.1-scheduling-domain] --> S42[4.2-validation-policies]
    S42 --> S43[4.3-scheduling-application]
    S43 --> S44[4.4-scheduling-persistence]
    S44 --> S45[4.5-scheduling-http]
    S45 --> S46[4.6-schedule-notifications]
    S45 --> S47[4.7-schedule-image]
    S45 --> S48[4.8-scheduling-settings]
  end
  subgraph Step5[Step 5 — Auto-preenchimento]
    S51[5.1-autofill-domain] --> S52[5.2-autofill-delivery]
  end
  subgraph Step6[Step 6 — Implantação piloto]
    S61[6.1-hosting-study] --> S62[6.2-deploy-pipeline]
    S62 --> S63[6.3-ops-baseline]
  end
  subgraph Step7[Step 7 — Ponto Control iD]
    S71[7.1-controlid-spike] --> S72[7.2-timeclock-domain]
    S71 --> S73[7.3-controlid-adapter]
    S72 --> S74[7.4-timeclock-delivery]
    S74 --> S75[7.5-timeclock-http]
  end
  subgraph Step8[Step 8 — Hub v1]
    S81[8.1-hub-read-models] --> S82[8.2-hub-http]
  end
  subgraph Step9[Step 9 — Estoque]
    S91[9.1-catalog-products]
    S92[9.2-inventory-ledger]
    S93[9.3-nfe-xml-reader]
    S94[9.4-invoice-receiving]
    S95[9.5-recipes]
    S96[9.6-sales-depletion]
    S97[9.7-replenishment-alerts]
    S92 --> S94
    S93 --> S94
    S91 --> S95
    S92 --> S95
    S95 --> S96
    S92 --> S97
  end
  subgraph Step10[Step 10 — Eyemobile]
    S101[10.1-daily-sales-import]
    S102[10.2-eyemobile-adapter]
    S103[10.3-eyemobile-connection]
    S104[10.4-scheduled-sales-sync]
    S105[10.5-catalog-import-from-pos]
    S106[10.6-eyemobile-live-validation]
    S101 --> S102
    S102 --> S103
    S103 --> S104
    S103 --> S105
    S103 --> S106
  end
  subgraph Step11[Step 11 — Pedidos em mesa]
    S111[11.1-ordering-domain]
    S112[11.2-ordering-staff-api]
    S113[11.3-digital-menu]
    S114[11.4-public-table-ordering]
    S115[11.5-table-orders-to-pos]
    S111 --> S112
    S112 --> S114
    S113 --> S114
    S114 --> S115
  end
  subgraph Step12[Step 12 — Delivery]
    S121[12.1-delivery-domain]
    S122[12.2-delivery-http]
    S123[12.3-delivery-runs]
    S124[12.4-courier-link]
    S125[12.5-delivery-orders-from-pos]
    S121 --> S122
    S122 --> S123
    S123 --> S124
    S122 --> S125
  end
  subgraph Step13[Step 13 — Auto-cadastro e cobrança]
    S131[13.1-billing-domain]
    S132[13.2-billing-http]
    S133[13.3-payment-gateway-adapter]
    S134[13.4-overdue-access-policy]
    S135[13.5-self-signup]
    S136[13.6-module-settings]
    S131 --> S132
    S132 --> S133
    S132 --> S134
    S132 --> S135
  end
  S12 --> S21
  S25 --> S31
  S35 --> S26
  S31 --> S41
  S45 --> S51
  S45 --> S61
  S12 --> S71
  S45 --> S72
  S75 --> S81
  S52 --> S81
  S43 --> S39
  S37 --> S27
  S27 --> S310
  S310 --> S45
  S101 --> S96
  S91 --> S105
  S91 --> S113
  S103 --> S115
  S103 --> S125
  S27 --> S91 & S92 & S101 & S136
```

## Tabela de Steps

| ID | Step | Resultado de negócio | Status | Stages |
|---|---|---|---|---|
| 1 | Fundação do repositório | Repo com scaffolding hexagonal, gates locais e CI verdes | done | 1.1 → 1.2 |
| 2 | Restaurante e acesso | Restaurante (tenant) e unidades existem no sistema; pessoas entram com papel certo (dono/gerente/RH/funcionário + admin plataforma) | in_progress | 2.1 → 2.7 |
| 3 | Equipe da unidade | Gerente cadastra funções customizadas e funcionários com jornada (fixa/sob demanda), preferências e indisponibilidades | in_progress | 3.1 → 3.11 |
| 4 | Escala manual publicável | Gerente monta, valida e publica a escala; funcionário consulta; planilha/papel aposentados | in_progress | 4.1 → 4.8 |
| 5 | Auto-preenchimento | Escala se monta sozinha respeitando regras e justiça distributiva; gerente só ajusta | in_progress | 5.1 → 5.2 |
| 6 | Implantação piloto | Sistema no ar para o restaurante piloto usar no dia a dia | in_progress | 6.1 → 6.3 |
| 7 | Ponto (Control iD) | Previsto × realizado visível sem conferência manual | in_progress | 7.1 → 7.5 |
| 8 | Hub v1 | Diretores analisam a operação (cobertura, cumprimento, extras) por unidade e na Unidade Geral | in_progress | 8.1 → 8.2 |
| 9 | Estoque de insumos | Entrada por NF, baixa por fechamento × ficha técnica, alertas de reposição | in_progress | 9.1 → 9.7 |
| 10 | Integração Eyemobile | Fechamento de caixa entra sozinho no sistema | in_progress | 10.1 → 10.6 |
| 11 | Pedidos em mesa | Cliente pede por tablet na mesa ou QR code | in_progress | 11.1 → 11.5 |
| 12 | Delivery | Entregadores e rotas gerenciados | in_progress | 12.1 → 12.5 |
| 13 | Auto-cadastro e cobrança | Dono se cadastra, paga e usa sem intervenção do admin | in_progress | 13.1 → 13.6 |

**Legenda de status (Step):** `not_started`, `in_progress`, `blocked`, `done`, `deprecated`.

## Tabela de Stages

| Stage | Título | Camada-alvo | Status | Depende de |
|---|---|---|---|---|
| `1.1-bootstrap` | Bootstrap do projeto | bootstrap | done | — |
| `1.2-ci` | CI no GitHub Actions | bootstrap | done | `1.1-bootstrap` |
| `2.1-identity-domain` | Domínio de tenancy e acesso | domain | done | `1.2-ci` |
| `2.2-identity-application` | Use cases de tenancy e acesso | application | done | `2.1-identity-domain` |
| `2.3-identity-persistence` | Persistência de identity | adapters/out/postgres | done | `2.2-identity-application` |
| `2.4-identity-http` | API de tenancy, usuários e auth | adapters/inbound/http | done | `2.3-identity-persistence` |
| `2.5-email-invite` | Convite por e-mail | vertical (identity) | done | `2.4-identity-http` |
| `2.6-identity-unit-of-work` | Fronteira transacional nos use cases de identity que escrevem mais de uma vez | application + adapters/out/postgres + tooling | done | `3.5-employee-login-link` |
| `2.7-identity-application-authorization` | Autorização na camada application de identity | application | done | `3.7-application-authorization`, #170 |
| `3.1-staff-domain` | Domínio de equipe | domain | done | `2.5-email-invite` |
| `3.2-staff-application` | Use cases de equipe | application | done | `3.1-staff-domain` |
| `3.3-staff-persistence` | Persistência de staff | adapters/out/postgres | done | `3.2-staff-application` |
| `3.4-staff-access-scope` | Acesso e escopo de equipe | identity (domain+application) + staff (domain, application, adapters/out) | done | `3.3-staff-persistence` |
| `3.6-staff-http` | API de equipe | adapters/inbound/http | done | `3.4-staff-access-scope` |
| `3.5-employee-login-link` | Criar login para funcionário | vertical (staff) + identity (domain, application) | done | `3.6-staff-http` |
| `3.7-application-authorization` | Autorização na camada application de staff | application | done | `3.5-employee-login-link` |
| `3.8-termination-access-scope` | Desligamento corta só o acesso que o registro concede | vertical (staff) + identity (application, fachada) | done | `3.5-employee-login-link` |
| `3.9-error-hierarchy` | Hierarquia de exceções sem protocolo HTTP | shared (domain + application) + identity/staff/scheduling (application, adapters/inbound/http) | done | `3.6-staff-http`, `4.3-scheduling-application`, #45 |
| `3.10-login-link-management` | Vincular, desvincular e trocar o login de um registro | vertical (staff) + identity (fachada) | done | `3.8-termination-access-scope`, `2.7-identity-application-authorization`, #178 |
| `3.11-job-function-unit-enablement` | Habilitação de função de trabalho por unidade | vertical (staff) | done | `3.7-application-authorization`, `3.9-error-hierarchy` |
| `4.1-scheduling-domain` | Domínio da escala | domain | done | `3.1-staff-domain` |
| `4.2-validation-policies` | Políticas de validação configuráveis | domain | done | `4.1-scheduling-domain` |
| `4.3-scheduling-application` | Use cases da escala | application | done | `4.2-validation-policies` |
| `4.4-scheduling-persistence` | Persistência da escala + auditoria | adapters/out/postgres | done | `4.3-scheduling-application` |
| `4.5-scheduling-http` | API do editor e consulta de escala | adapters/inbound/http | done | `4.4-scheduling-persistence`, `3.10-login-link-management` |
| `4.6-schedule-notifications` | Notificação de publicação por e-mail | vertical (scheduling) | done | `4.5-scheduling-http` |
| `4.7-schedule-image` | Imagem/tabela da escala sob demanda | vertical (scheduling) | done | `4.5-scheduling-http` |
| `4.8-scheduling-settings` | Edição da configuração de escala do restaurante (calendário e validação) | vertical (scheduling) | done | `4.5-scheduling-http` |
| `5.1-autofill-domain` | Algoritmo de auto-preenchimento | domain | done | `4.5-scheduling-http` |
| `5.2-autofill-delivery` | Preview e aplicação do auto-fill | vertical (scheduling) | done | `5.1-autofill-domain` |
| `6.1-hosting-study` | Estudo de hospedagem (ADR) | bootstrap | in_progress | `4.5-scheduling-http` |
| `6.2-deploy-pipeline` | CD para development/production (adiada em 2026-12-28 pelo dono: por enquanto tudo roda local) | bootstrap | draft | `6.1-hosting-study` |
| `6.3-ops-baseline` | Backup, healthcheck e runbook (entregue a parte sem hospedagem, #329; falta o que depende da 6.2: backup diário agendado e fora do provedor, monitor de uptime e o ensaio de restore registrado no runbook) | shared/infrastructure | in_progress | `6.2-deploy-pipeline` |
| `7.1-controlid-spike` | Spike API Control iD (ASSUM-1) | bootstrap | done | `1.2-ci` |
| `7.2-timeclock-domain` | Domínio de ponto e conciliação | domain | done | `7.1-controlid-spike`, `4.5-scheduling-http` |
| `7.3-controlid-adapter` | Adapter Control iD (leitura do AFD pela nuvem do RHiD) | adapters/out/controlid | done | `7.1-controlid-spike` |
| `7.4-timeclock-delivery` | Use cases e persistência do previsto × realizado | application + adapters/out/postgres | done | `7.2-timeclock-domain` |
| `7.5-timeclock-http` | API de ponto: sincronizar, previsto × realizado, tolerâncias | adapters/inbound/http | done | `7.4-timeclock-delivery` |
| `8.1-hub-read-models` | Read models do hub | application | done | `7.5-timeclock-http`, `5.2-autofill-delivery` |
| `8.2-hub-http` | API dos painéis + Unidade Geral | adapters/inbound/http | done | `8.1-hub-read-models` |
| `9.1-catalog-products` | Produtos vendidos do restaurante | vertical (catalog) | done | `2.7-identity-application-authorization` |
| `9.2-inventory-ledger` | Insumos, lançamentos, contagem e saldo por unidade | vertical (inventory) | done | `2.7-identity-application-authorization` |
| `9.3-nfe-xml-reader` | Leitura do XML da NF-e | application (port) + adapters/out/nfe | done | — |
| `9.4-invoice-receiving` | Entrada de estoque pela nota de compra | vertical (inventory) | done | `9.2-inventory-ledger`, `9.3-nfe-xml-reader` |
| `9.5-recipes` | Ficha técnica dos produtos | vertical (inventory) + catalog (fachada) | done | `9.1-catalog-products`, `9.2-inventory-ledger` |
| `9.6-sales-depletion` | Baixa do estoque pela venda do dia | vertical (inventory) + catalog, pos (fachadas) | done | `9.5-recipes`, `10.1-daily-sales-import` |
| `9.7-replenishment-alerts` | Ponto de reposição e avisos | vertical (inventory) + identity (fachada) | done | `9.2-inventory-ledger` |
| `10.1-daily-sales-import` | Venda diária por arquivo, com totais do dia e do mês | vertical (pos) | done | `2.7-identity-application-authorization` |
| `10.2-eyemobile-adapter` | Cliente da API do Eyemobile | adapters/out/eyemobile (pos) | done | `10.1-daily-sales-import` |
| `10.3-eyemobile-connection` | Chaves, loja por unidade e sincronização manual | vertical (pos) | done | `10.2-eyemobile-adapter` |
| `10.4-scheduled-sales-sync` | Comando de sincronização diária | adapters/inbound/cli (pos) | done | `10.3-eyemobile-connection` |
| `10.5-catalog-import-from-pos` | Produtos trazidos do PDV | vertical (catalog) + pos (fachada) | done | `9.1-catalog-products`, `10.3-eyemobile-connection` |
| `10.6-eyemobile-live-validation` | Validação com a conta real (ASSUM-2) | adapters/out/eyemobile (pos) | draft | `10.3-eyemobile-connection` |
| `11.1-ordering-domain` | Mesa, atendimento e pedido | domain + application (ordering) | done | — |
| `11.2-ordering-staff-api` | Mesas, QR code e fila da cozinha | adapters/out/postgres + adapters/inbound/http (ordering) | done | `11.1-ordering-domain` |
| `11.3-digital-menu` | Cardápio: preço, ordem e esgotado por unidade | vertical (catalog) | done | `9.1-catalog-products` |
| `11.4-public-table-ordering` | Pedido do cliente pelo código da mesa | vertical (ordering) + catalog (fachada) | done | `11.2-ordering-staff-api`, `11.3-digital-menu` |
| `11.5-table-orders-to-pos` | Envio do pedido ao PDV | vertical (ordering) + pos (fachada) | done | `10.3-eyemobile-connection`, `11.4-public-table-ordering` |
| `12.1-delivery-domain` | Entregadores e entregas | domain + application (delivery) | done | — |
| `12.2-delivery-http` | API de entregadores e entregas | adapters/out/postgres + adapters/inbound/http (delivery) | done | `12.1-delivery-domain` |
| `12.3-delivery-runs` | Saídas com paradas em ordem | vertical (delivery) | done | `12.2-delivery-http` |
| `12.4-courier-link` | Página do entregador por link | vertical (delivery) | done | `12.3-delivery-runs` |
| `12.5-delivery-orders-from-pos` | Entregas trazidas do PDV | vertical (delivery) + pos (fachada) | done | `10.3-eyemobile-connection`, `12.2-delivery-http` |
| `13.1-billing-domain` | Plano e assinatura | domain + application (billing) | done | — |
| `13.2-billing-http` | API da assinatura e pagamento marcado pelo admin | adapters/out/postgres + adapters/inbound/http (billing) | done | `13.1-billing-domain` |
| `13.3-payment-gateway-adapter` | Cobrança pelo provedor de pagamento | vertical (billing) | done | `13.2-billing-http` |
| `13.4-overdue-access-policy` | Acesso do restaurante em atraso | vertical (billing) + shared/infrastructure/http | done | `13.2-billing-http` |
| `13.5-self-signup` | Cadastro público do restaurante | vertical (billing) + identity (fachada) | done | `13.2-billing-http` |
| `13.6-module-settings` | Módulos ligados por restaurante | vertical (identity) | done | `2.7-identity-application-authorization` |

**Legenda de status (Stage):** `draft`, `in_progress`, `review`, `done`, `archived`.

## Tabela de Issues

Issues **avulsas** — trabalho cujo concept+technical cabem no corpo da issue (fix, docs,
chore), sem pasta de Stage. O litmus está em [`PIPELINE.md`](./_arquivo/processo/PIPELINE.md) §4.5: se o corpo
vira um mini-concept, **promova a Stage**. Issue de Stage não entra aqui — vive na Tabela de
Stages, e seu número fica no `issue_id` do `technical.md`.

| Issue | Título | BC | Camada-alvo | Status | Depende de |
|---|---|---|---|---|---|
| [#2](https://github.com/MarceloSanC/restaurant-hub/issues/2) | Adaptar fluxo de Step (prompt, ADR e gates) ao restaurant-hub | shared | docs + scripts | done | — |
| [#6](https://github.com/MarceloSanC/restaurant-hub/issues/6) | Plugar `configure_logging` no boot da aplicação | shared | shared/infrastructure + bootstrap | done | — |
| [#7](https://github.com/MarceloSanC/restaurant-hub/issues/7) | Alinhar hook mirrors-mypy e prevenir drift de versão dos hooks pre-commit | shared | tooling | done | — |
| [#8](https://github.com/MarceloSanC/restaurant-hub/issues/8) | Definir política de fim de linha com `.gitattributes` e renormalizar | shared | repo | done | — |
| [#10](https://github.com/MarceloSanC/restaurant-hub/issues/10) | Ativar modo autônomo para as stages 1.2→3.5 (ADR 0.0.0004 accepted) | shared | docs | done | — |
| [#12](https://github.com/MarceloSanC/restaurant-hub/issues/12) | Padronizar placeholders de Stage que viram comando (stage_id × número) | shared | docs + tooling | done | — |
| [#16](https://github.com/MarceloSanC/restaurant-hub/issues/16) | `check_stage_issue.py` aprova issue CLOSED (busca state mas não usa) | shared | tooling | done | — |
| [#26](https://github.com/MarceloSanC/restaurant-hub/issues/26) | Registrar no log a causa suprimida dos 401/403 | identity | adapters/inbound/http | done | #6 |
| [#29](https://github.com/MarceloSanC/restaurant-hub/issues/29) | Doc de domínio do BC staff — gate do Step 3 | staff | docs | done | — |
| [#30](https://github.com/MarceloSanC/restaurant-hub/issues/30) | Backfill do doc de domínio de identity — pendência do gate do Step 2 | identity | docs | done | — |
| [#34](https://github.com/MarceloSanC/restaurant-hub/issues/34) | Promover o sufixo `[N.M/task-NN-fix]` de commits de correção de checkpoint a convenção | shared | docs + tooling | done | — |
| [#37](https://github.com/MarceloSanC/restaurant-hub/issues/37) | Varrer `workforce.md` contra os ADRs 3.1.x — três lacunas declaradas abertas já foram fechadas | staff | docs | done | — |
| [#45](https://github.com/MarceloSanC/restaurant-hub/issues/45) | Gates para as violações de arquitetura invisíveis aos contratos de import | shared | tooling + tests | done | — |
| [#47](https://github.com/MarceloSanC/restaurant-hub/issues/47) | Mover o tradutor de acesso do composition root para `adapters/out/identity` | staff | adapters/out + composition_root | done | #43, #45 |
| [#52](https://github.com/MarceloSanC/restaurant-hub/issues/52) | Doc de domínio do BC scheduling — gate do Step 4 | scheduling | docs | done | — |
| [#56](https://github.com/MarceloSanC/restaurant-hub/issues/56) | Harness: triagem por evidência, subagentes de pesquisa, guard de worktree e validação de skills | shared | tooling + docs | done | — |
| [#58](https://github.com/MarceloSanC/restaurant-hub/issues/58) | `worktree-new.py` não reescreve `DATABASE_URL` — integração da worktree roda contra o Postgres do checkout principal | shared | tooling + docs | done | — |
| [#59](https://github.com/MarceloSanC/restaurant-hub/issues/59) | Fechar os achados documentais da auditoria pós-merge da Stage 3.5 | staff | docs | done | #51 |
| [#61](https://github.com/MarceloSanC/restaurant-hub/issues/61) | `Cache-Control: no-store` nas respostas que carregam token ou link de definição de senha | shared | adapters/inbound/http | done | — |
| [#65](https://github.com/MarceloSanC/restaurant-hub/issues/65) | Trazer do financial-forecasting o harness posterior à #56 | shared | tooling + docs | done | #56 |
| [#67](https://github.com/MarceloSanC/restaurant-hub/issues/67) | Compor o provisionamento restaurante + dono numa unidade de trabalho (gatilho do ADR 2.4.0003) | identity | application + adapters/inbound/http | done | `2.6-identity-unit-of-work` |
| [#68](https://github.com/MarceloSanC/restaurant-hub/issues/68) | Edição concorrente do registro não pode apagar o vínculo de login (`user_id` condicional) | staff | application + adapters/out | done | — |
| [#75](https://github.com/MarceloSanC/restaurant-hub/issues/75) | Negar na application de staff ator que o guard não emitiu (drivers fora da borda HTTP) | staff | application | done | `3.7-application-authorization` |
| [#76](https://github.com/MarceloSanC/restaurant-hub/issues/76) | Validar identificador fora da borda HTTP antes de autorizar | staff | application | done | `3.7-application-authorization` |
| [#77](https://github.com/MarceloSanC/restaurant-hub/issues/77) | Trocar o ponteiro `(#49)` da fachada de identity e do ADR 3.5.0001 pelo ADR 3.7.0001 | identity | docs + application (fachada) | done | `3.7-application-authorization` |
| [#78](https://github.com/MarceloSanC/restaurant-hub/issues/78) | Medir sob carga o custo da dupla autorização de staff (borda + use case) | staff | ops (medição) | blocked | `6.3-ops-baseline` |
| [#79](https://github.com/MarceloSanC/restaurant-hub/issues/79) | Citar o roadmap por âncora estável em vez de número de linha (gate no `docs-check`) | shared | docs + tooling | done | — |
| [#81](https://github.com/MarceloSanC/restaurant-hub/issues/81) | Merge do auditor de dentro da worktree não apaga a branch remota | shared | docs + tooling | done | — |
| [#82](https://github.com/MarceloSanC/restaurant-hub/issues/82) | Tripwire para campo de credencial em resposta que nasça sem a marca `x-credential` (especulativa; disparo: rota de reemissão do link ou primeiro frontend do Step 3) | shared | tests (e2e) | done | #61 |
| [#84](https://github.com/MarceloSanC/restaurant-hub/issues/84) | Worktree nova pode herdar a porta de um Postgres órfão | shared | tooling | done | #58 |
| [#85](https://github.com/MarceloSanC/restaurant-hub/issues/85) | `make migrate` e `make run` sem a guarda da `DATABASE_URL` da worktree | shared | tooling | done | #58 |
| [#86](https://github.com/MarceloSanC/restaurant-hub/issues/86) | `migrations/env.py` ignora a `sqlalchemy.url` passada pelo chamador | shared | migrations + tests | done | #58 |
| [#87](https://github.com/MarceloSanC/restaurant-hub/issues/87) | Mutação noturna morre na coleta — `.claude/` fora do `also_copy` | shared | tooling + ci | done | — |
| [#90](https://github.com/MarceloSanC/restaurant-hub/issues/90) | Hook `commit-msg` aceita a Stage como escopo de commit | shared | tooling | done | — |
| [#91](https://github.com/MarceloSanC/restaurant-hub/issues/91) | `scripts/` fora do `mypy --strict` e do gate de cobertura | shared | tooling | done | — |
| [#93](https://github.com/MarceloSanC/restaurant-hub/issues/93) | Política de fim de linha do editor — VS Code grava CRLF em arquivo novo (especulativa; disparo: aviso no uso diário ou primeiro colaborador externo) | shared | repo | open | #8 |
| [#97](https://github.com/MarceloSanC/restaurant-hub/issues/97) | Nenhum teste trava a ligação dos validadores de docs no target `docs-check` do `Makefile` | shared | tooling + tests | done | #12 |
| [#98](https://github.com/MarceloSanC/restaurant-hub/issues/98) | Passo 1 do RUNBOOK usa `$issue` antes de defini-la | shared | docs | done | — |
| [#99](https://github.com/MarceloSanC/restaurant-hub/issues/99) | `make check` sem conferência de formatação e lint fora de `migrations/` | shared | tooling | done | #7 |
| [#100](https://github.com/MarceloSanC/restaurant-hub/issues/100) | Hooks do git compartilhados apontam para o venv de uma worktree — `worktree-rm` quebra os commits das demais | shared | tooling | done | #7 |
| [#102](https://github.com/MarceloSanC/restaurant-hub/issues/102) | Frontmatter YAML e `references` dos docs de ADR e de domínio sem validação no `docs-check` | shared | tooling | done | — |
| [#105](https://github.com/MarceloSanC/restaurant-hub/issues/105) | Identificadores locais do domínio de scheduling em inglês | scheduling | domain | done | — |
| [#106](https://github.com/MarceloSanC/restaurant-hub/issues/106) | Edição da configuração de validação e calendário do restaurante sem dono no roadmap — promovida à Stage `4.8-scheduling-settings` | scheduling | docs (roadmap) | done | `4.3-scheduling-application` |
| [#107](https://github.com/MarceloSanC/restaurant-hub/issues/107) | Vincular login existente a registro de funcionário — promovida à Stage `3.10-login-link-management` | staff | docs (roadmap) | done | — |
| [#108](https://github.com/MarceloSanC/restaurant-hub/issues/108) | Remoção concorrente com R17 não pode apagar registro já vinculado (conta órfã) | staff | application + adapters/out | done | #68 |
| [#114](https://github.com/MarceloSanC/restaurant-hub/issues/114) | Provisionar o dono do restaurante por convite em vez de senha escolhida pela plataforma | identity | application + adapters/inbound/http | done | #67 |
| [#115](https://github.com/MarceloSanC/restaurant-hub/issues/115) | Autorizar o próprio alvo nos use cases de identity (formato da 3.7) — decisão: ADR 0.0.0020, Stage `2.7-identity-application-authorization` | identity | docs (ADR) | done | #67 |
| [#116](https://github.com/MarceloSanC/restaurant-hub/issues/116) | Citações por número de linha a `docs/domain/**` sem gate; válvula de `references` do `shift-scheduling.md` depende delas | shared | tooling | done | #102 |
| [#117](https://github.com/MarceloSanC/restaurant-hub/issues/117) | Tabela consolidada de lacunas do `shift-scheduling.md` §6 sem guarda, com linhas de Stages `done` | scheduling | docs | done | #102 |
| [#127](https://github.com/MarceloSanC/restaurant-hub/issues/127) | Comentário de `role.py` ainda proíbe toda permissão de escala ao `hr` — superado pelo ADR 4.1.0004 | identity | domain (comentário) | done | #30 |
| [#128](https://github.com/MarceloSanC/restaurant-hub/issues/128) | ADR 2.5.0002 §5 descreve um reconvite que o concept 2.5 recusa com 409 | identity | docs | done | #30 |
| [#129](https://github.com/MarceloSanC/restaurant-hub/issues/129) | Numeração das decisões de kickoff diverge entre ADRs, concepts e código | shared | docs | done | #30 |
| [#132](https://github.com/MarceloSanC/restaurant-hub/issues/132) | Workers do mutmut disputam o mesmo Postgres — mortes falsas na corrida de mutação | shared | tooling + ci | done | #87 |
| [#134](https://github.com/MarceloSanC/restaurant-hub/issues/134) | Identificadores locais em português na application de scheduling (`_UM_DIA`) | scheduling | application + adapters | done | #105 |
| [#135](https://github.com/MarceloSanC/restaurant-hub/issues/135) | Identificadores em português na application e nos adapters de staff | staff | application + adapters | done | #105 |
| [#136](https://github.com/MarceloSanC/restaurant-hub/issues/136) | Identificadores em português no BC identity | identity | todas as camadas | done | #105 |
| [#137](https://github.com/MarceloSanC/restaurant-hub/issues/137) | Identificadores em português no kernel compartilhado | shared | infrastructure | done | #105 |
| [#139](https://github.com/MarceloSanC/restaurant-hub/issues/139) | `develop` vermelho — detector do `also_copy` toma fixture sob `tmp_path` por citação | shared | tooling + tests | done | #84, #87 |
| [#143](https://github.com/MarceloSanC/restaurant-hub/issues/143) | `worktree-new`/`worktree-rm` — encoding do git, raiz do checkout principal e issue-first sem `gh` | shared | tooling | done | #91 |
| [#154](https://github.com/MarceloSanC/restaurant-hub/issues/154) | Citações por número de linha a `overview.md`, ADRs e código sem gate | shared | tooling | done | #116 |
| [#155](https://github.com/MarceloSanC/restaurant-hub/issues/155) | 14 mutantes sobreviventes no código de autorização (`authorize_action`, `dependencies`) | identity | tests | done | #132 |
| [#158](https://github.com/MarceloSanC/restaurant-hub/issues/158) | Marca de lacuna em prosa livre escapa da regra 8 do `check_doc_frontmatter` | shared | tooling | done | #117 |
| [#162](https://github.com/MarceloSanC/restaurant-hub/issues/162) | Trazer `stage-audit` e `issue-audit` para até 500 linhas (`KNOWN_DEBT` do `check_harness`) | shared | tooling + .claude | done | #65 |
| [#163](https://github.com/MarceloSanC/restaurant-hub/issues/163) | Orçamento de 1 a 3 `make check` por Stage no lugar do gate por Task | shared | tooling + docs | done | #65 |
| [#164](https://github.com/MarceloSanC/restaurant-hub/issues/164) | Fechamento autônomo da auditoria e merge de Step sem OK humano | shared | docs + .claude | done | #65 |
| [#165](https://github.com/MarceloSanC/restaurant-hub/issues/165) | Hook `publish_guard` trava push e merge fora dos gates | shared | tooling (.claude/hooks) | open | #65, #164 |
| [#166](https://github.com/MarceloSanC/restaurant-hub/issues/166) | Issue Forms, hook `issue_guard` e roadmap sem Tabela de Issues | shared | tooling + docs + .github | open | #65 |
| [#167](https://github.com/MarceloSanC/restaurant-hub/issues/167) | Harness de arquitetura com gates AST, skill e revisor | shared | tooling + .claude | open | #65 |
| [#168](https://github.com/MarceloSanC/restaurant-hub/issues/168) | `pytest-xdist` com banco isolado por worker | shared | tooling + tests | done | #65 |
| [#169](https://github.com/MarceloSanC/restaurant-hub/issues/169) | Skill `data-shape-evidence` para medir o dado no Postgres antes de decidir (+ `session-orchestration` do food-intel) | shared | docs (.claude/skills) | done | #65 |
| [#170](https://github.com/MarceloSanC/restaurant-hub/issues/170) | Falha de envio do convite vai ao log com traceback e pode vazar destinatário e link | identity | application + adapters/inbound/http | done | #114 |
| [#171](https://github.com/MarceloSanC/restaurant-hub/issues/171) | O piloto não pode subir com o `ConsoleSender`, que imprime o link de convite no log (fail-fast do boot entregue, ADR 0.0.0030; o adapter real fica na 6.2) | shared | infrastructure + composition root | open | #114 |
| [#172](https://github.com/MarceloSanC/restaurant-hub/issues/172) | Corrigir o convite de um dono provisionado com e-mail errado | identity | application + adapters/inbound/http | done | #114 |
| [#174](https://github.com/MarceloSanC/restaurant-hub/issues/174) | Citações por número de linha a `LAYOUT.md`, concepts/technicals de Stage e runbooks sem gate | shared | tooling | done | #154 |
| [#175](https://github.com/MarceloSanC/restaurant-hub/issues/175) | Falha de envio do convite de login de funcionário vai ao log com traceback e pode vazar destinatário e link | staff + identity | application + adapters/out/identity | done | #170 |
| [#178](https://github.com/MarceloSanC/restaurant-hub/issues/178) | Stage 3.8 fechou como `stage 3.7: complete` e o `check_stage_deps` trava quem depende dela | shared | docs + tooling | done | — |
| [#180](https://github.com/MarceloSanC/restaurant-hub/issues/180) | Marca fechada "fechada pela Stage N.M" não é conferida contra o roadmap | shared | tooling | done | #158 |
| [#185](https://github.com/MarceloSanC/restaurant-hub/issues/185) | Dois `stage 3.7: complete` no histórico: o `check_stage_deps` não distingue qual Stage o commit reservado fechou | shared | tooling | done | — |
| [#190](https://github.com/MarceloSanC/restaurant-hub/issues/190) | Subir o teto da orquestração autônoma de 3 para 6 worktrees | shared | docs + .claude | done | — |
| [#194](https://github.com/MarceloSanC/restaurant-hub/issues/194) | Impedir que se apague funcionário ou função que a escala ou o ponto ainda cita (ADR 0.0.0043) | staff + scheduling + timeclock | application + adapters/out + frontend | done | `4.4-scheduling-persistence` |
| [#195](https://github.com/MarceloSanC/restaurant-hub/issues/195) | Atualizar os textos de "repo privado" e decidir os Required Status Checks agora que o repo é público | shared | docs + .claude + .github | open | — |
| [#196](https://github.com/MarceloSanC/restaurant-hub/issues/196) | `check_harness` não lê o conteúdo de `reference/` nem resolve âncora de link de skill | shared | tooling | done | #162 |
| [#197](https://github.com/MarceloSanC/restaurant-hub/issues/197) | "Falso vermelho ambiental" da `stage-audit` cita uma checagem da Fase B que não existe | shared | .claude | open | #162 |
| [#198](https://github.com/MarceloSanC/restaurant-hub/issues/198) | Fuso por unidade em `Unit.timezone` (ADR 4.1.0005) | identity | domain + adapters/out | done | `4.4-scheduling-persistence` |
| [#199](https://github.com/MarceloSanC/restaurant-hub/issues/199) | Write skew de fronteira entre publicações em semanas adjacentes | scheduling | application + adapters/out | done | `4.4-scheduling-persistence` |
| [#200](https://github.com/MarceloSanC/restaurant-hub/issues/200) | Auditorias (`stage-audit`, `issue-audit`) e prompt do orquestrador leem o plano de gates do ADR 0.0.0021 | shared | docs + .claude | done | #163, #162 |
| [#201](https://github.com/MarceloSanC/restaurant-hub/issues/201) | Gate mecânico do plano de gates no `technical.md` novo e bloco de comando no `check_docs_pointers` (especulativa) | shared | tooling | done | #163 |
| [#205](https://github.com/MarceloSanC/restaurant-hub/issues/205) | Decidir a extração da emissão do token de convite, hoje em cinco use cases de identity | identity | application | done | #184 |
| [#206](https://github.com/MarceloSanC/restaurant-hub/issues/206) | Alteração concorrente das unidades de uma função remove unidade sem alcance (escrita condicional em `update_enablement`) | staff | application + adapters/out | done | `3.11-job-function-unit-enablement` |
| [#207](https://github.com/MarceloSanC/restaurant-hub/issues/207) | Decidir o alcance por unidade em renomear e apagar função restrita | staff | application + adapters/inbound/http | done | `3.11-job-function-unit-enablement` |
| [#208](https://github.com/MarceloSanC/restaurant-hub/issues/208) | Docstring de `permission.py` com `manage_job_functions` exercida em unidade nomeada | identity | docs (domain) | open | `3.11-job-function-unit-enablement` |
| [#209](https://github.com/MarceloSanC/restaurant-hub/issues/209) | Decidir se a demanda da unidade se restringe às funções habilitadas nela | scheduling | application | done | `3.11-job-function-unit-enablement` |
| [#210](https://github.com/MarceloSanC/restaurant-hub/issues/210) | Persistir em artefato as disposições dos Checkpoints A e B | shared | docs + .claude | done | — |
| [#211](https://github.com/MarceloSanC/restaurant-hub/issues/211) | Fechar no `ProvisionAccountUseCase` o papel que a fachada já restringe (resíduo da Stage 2.7) | identity | application | done | #184 |
| [#212](https://github.com/MarceloSanC/restaurant-hub/issues/212) | Cobrar no `make docs-check` o vocabulário do campo `Verificado:` dos registros de decisão | shared | tooling | done | — |
| [#216](https://github.com/MarceloSanC/restaurant-hub/issues/216) | Pôr os testes sob o `mypy` do gate ou declarar a exclusão | shared | tooling | done | — |
| [#217](https://github.com/MarceloSanC/restaurant-hub/issues/217) | Pôr o adapter Postgres da escala no escopo da mutação noturna | scheduling | tooling + tests | done | `4.4-scheduling-persistence` |
| [#224](https://github.com/MarceloSanC/restaurant-hub/issues/224) | Fixar o corpo do PR como lugar do plano de gates da issue avulsa | shared | docs + .claude | done | #200 |
| [#225](https://github.com/MarceloSanC/restaurant-hub/issues/225) | Leitura de função responde 422 espúrio quando a habilitação muda no meio da remontagem | staff | adapters/out | done | #206 |
| [#226](https://github.com/MarceloSanC/restaurant-hub/issues/226) | Decidir o controle otimista (`ETag`/`If-Match`) das edições de equipe (especulativa) | staff | application + adapters | open | — |
| [#233](https://github.com/MarceloSanC/restaurant-hub/issues/233) | Fechar os pontos cegos da varredura de alcance dos use cases facade-only | identity | tests | done | #211 |
| [#234](https://github.com/MarceloSanC/restaurant-hub/issues/234) | A fachada de provisionamento lê `PROVISIONABLE_ROLES` em vez do literal | identity | application | done | #211, `3.10-login-link-management` |
| [#236](https://github.com/MarceloSanC/restaurant-hub/issues/236) | Alterar o fuso de uma unidade já criada | identity | domain + application + adapters | done | #198 |
| [#237](https://github.com/MarceloSanC/restaurant-hub/issues/237) | Conferir o `Verificado:` das decisões gravadas fora da forma do §5 da `evidence-resolution` | shared | tooling | open | #212 |
| [#241](https://github.com/MarceloSanC/restaurant-hub/issues/241) | Fechar com lock por `user_id` o resíduo da corrida de fim de vínculo na unidade | staff | application + adapters/out | done | `3.10-login-link-management` |
| [#242](https://github.com/MarceloSanC/restaurant-hub/issues/242) | Dar escrita própria ao estado ativo do registro de funcionário | staff | application + adapters/out | done | `3.10-login-link-management` |
| [#243](https://github.com/MarceloSanC/restaurant-hub/issues/243) | Derivar a tabela de auxiliares que escrevem da regra 10 | shared | tooling | done | `3.10-login-link-management` |
| [#244](https://github.com/MarceloSanC/restaurant-hub/issues/244) | A imagem instala dependências sem o `uv.lock` | shared | docker + .github | done | — |
| [#246](https://github.com/MarceloSanC/restaurant-hub/issues/246) | Repetir no import-linter o alcance dos use cases facade-only de identity | identity | tooling | done | #233 |
| [#248](https://github.com/MarceloSanC/restaurant-hub/issues/248) | Decidir se gerente de restaurante de uma unidade volta a renomear e apagar funções de todas as unidades | staff | application | open | #207 |
| [#258](https://github.com/MarceloSanC/restaurant-hub/issues/258) | "Minha escala" composta entre unidades e as unidades do próprio login | scheduling | adapters/inbound/http + identity ou staff | done | `4.5-scheduling-http` |
| [#259](https://github.com/MarceloSanC/restaurant-hub/issues/259) | Desativar e reativar conta, no gatilho do ADR 3.5.0003 §5 | identity | domain + application + adapters + migration | done | `4.5-scheduling-http` |
| [#260](https://github.com/MarceloSanC/restaurant-hub/issues/260) | Classificar na regra 10 todo port de saída que não é repositório | shared | tooling | done | #243 |
| [#262](https://github.com/MarceloSanC/restaurant-hub/issues/262) | Pôr a fachada de identity no escopo da mutação de acesso | identity | tooling + tests | open | #217 |
| [#265](https://github.com/MarceloSanC/restaurant-hub/issues/265) | O `lock-check` do CI passa com o lock defasado porque o `uv sync` o reescreve antes | shared | .github + tests | done | #244 |
| [#269](https://github.com/MarceloSanC/restaurant-hub/issues/269) | Devolver ao RH a criação de gerente | identity | application + docs | done | `4.5-scheduling-http` |
| [#272](https://github.com/MarceloSanC/restaurant-hub/issues/272) | Decidir a rota composta de "minha escala" entre unidades | scheduling | adapters/inbound/http + identity ou staff | open | #258 |
| [#282](https://github.com/MarceloSanC/restaurant-hub/issues/282) | Admin da plataforma acessa um restaurante como dono | identity | application + adapters + migration | done | #258 |
| [#288](https://github.com/MarceloSanC/restaurant-hub/issues/288) | Monorepo: backend em `backend/` e frontend em `frontend/`, com o histórico do frontend | shared | estrutura + .github + .claude + tooling | done | — |
| [#319](https://github.com/MarceloSanC/restaurant-hub/issues/319) | Liberar a leitura da configuração da escala a todo papel do tenant | scheduling | identity domain + scheduling application + adapters/inbound/http | done | `4.8-scheduling-settings` |
| [#322](https://github.com/MarceloSanC/restaurant-hub/issues/322) | O aviso de publicação lê o e-mail de login pela `IdentityFacade` | scheduling + identity | application + adapters/out | done | `4.6-schedule-notifications`, #284 |
| [#328](https://github.com/MarceloSanC/restaurant-hub/issues/328) | Listar usuários do restaurante e editar papel e unidades | identity | domain + application + adapters | done | #269, #282, #319 |
| [#426](https://github.com/MarceloSanC/restaurant-hub/issues/426) | Nome do autor nas leituras, chave de idempotência em três escritas e motivo da recusa da nota. Entregues a chave e o motivo; o nome, que a conta não tinha, passou para a #437 | inventory + ordering | domain + application + adapters + migration | done | `9.4-invoice-receiving`, `11.4-public-table-ordering` |
| [#437](https://github.com/MarceloSanC/restaurant-hub/issues/437) | Nome na conta da pessoa, nome de quem lançou nas leituras e chave de idempotência ao criar entrega e entregador | identity + inventory + ordering + pos + delivery | domain + application + adapters + migration | done | #425, #426 |
| [#451](https://github.com/MarceloSanC/restaurant-hub/issues/451) | Consertos da conta: e-mail do dono convidado, novo link em mãos, nome da unidade e teto de tamanho em toda entrada | identity + staff + inventory + shared | domain + application + adapters + frontend | done | #172, #437 |
| [#456](https://github.com/MarceloSanC/restaurant-hub/issues/456) | Nome de quem fez a baixa do dia, na consulta da baixa e na tela | inventory | application + adapters/inbound/http + frontend | done | #437 |
| [#440](https://github.com/MarceloSanC/restaurant-hub/issues/440) | Saída que some da lista à meia-noite, limite próprio para o código que não abre nada (mesa e link do entregador) e baixa do dia aberto | delivery + ordering + inventory | application + adapters + frontend | done | `9.6-sales-depletion`, `11.4-public-table-ordering`, `12.4-courier-link` |
| [#445](https://github.com/MarceloSanC/restaurant-hub/issues/445) | Item da nota que não é estoque: marcar na prévia, lembrar na próxima nota e nunca lançar (ADR 9.4.0003) | inventory | domain + application + adapters + migration + frontend | done | `9.4-invoice-receiving` |
| [#380](https://github.com/MarceloSanC/restaurant-hub/issues/380) | Montagem dividida por bounded context: um arquivo por módulo e o contêiner agrupado (ADR 0.0.0042) | shared | composition_root + tooling | done | #376 |

**Legenda de status (issue):** `open`, `blocked`, `placeholder`, `done`. Vocabulário ditado pelo
consumidor desta tabela, [`PROMPT-issue-single-session.md`](./_arquivo/processo/PROMPT-issue-single-session.md):
`placeholder` = marcador de backlog sem DoD (não implementar direto); `blocked` = dependência
externa não resolvida; `done` é o estado final que o prompt grava ao fechar (§DoD).

---

## Detalhamento por Step

O detalhamento por Step (blocos por Stage, file-scope e notas de fechamento) foi arquivado em
[`_arquivo/roadmap-detalhamento-por-step.md`](./_arquivo/roadmap-detalhamento-por-step.md) na issue #279.
O escopo de uma Stage ou issue nova vai no corpo da issue ([`COMO-TRABALHAMOS.md`](./COMO-TRABALHAMOS.md) §1).

Bounded contexts declarados (o `scripts/check_adr_bounded_context.py` lê daqui o conjunto válido
para o `bounded_context` dos ADRs; BC novo entra nesta lista no PR que o cria):

```yaml
bounded_context: identity
bounded_context: staff
bounded_context: scheduling
bounded_context: shared
bounded_context: timeclock
bounded_context: hub
bounded_context: catalog
bounded_context: inventory
bounded_context: pos
bounded_context: ordering
bounded_context: delivery
bounded_context: billing
```

---

## Steps 9 a 13 — escopo das Stages

Decomposição da issue #330. Aqui fica o mínimo para abrir a issue de cada Stage; o detalhe vai no
corpo dela ([`COMO-TRABALHAMOS.md`](./COMO-TRABALHAMOS.md) §1). Donos dos dados e travessias entre
módulos: [ADR 0.0.0034](./adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md). As
perguntas de negócio, com opções e efeito, estão no corpo da
[issue #330](https://github.com/MarceloSanC/restaurant-hub/issues/330); a coluna "Padrão" da tabela
de premissas abaixo é o que se constrói enquanto não há resposta. As telas são Stages do
[roadmap do frontend](../../frontend/docs/roadmap.md).

### Step 9 — Estoque de insumos

| Stage | Entrega | Fora da Stage |
|---|---|---|
| `9.1-catalog-products` | Produto vendido do restaurante: nome, grupo, ativo, código no PDV. Cria o BC `catalog` e a fachada de leitura | preço e cardápio (`11.3`) |
| `9.2-inventory-ledger` | Insumo com unidade de medida; por unidade do restaurante, entrada manual, perda, contagem e saldo. Cria o BC `inventory` | custo médio, lote, validade, transferência entre unidades |
| `9.3-nfe-xml-reader` | Port e adapter que leem o XML da NF-e e devolvem fornecedor, chave, itens, quantidades e valores; testado com arquivos fictícios | busca automática na Receita |
| `9.4-invoice-receiving` | Subir o XML, ligar item do fornecedor a insumo com fator de conversão (caixa → unidade) lembrado na próxima nota, e lançar a entrada; a mesma nota não entra duas vezes | contas a pagar |
| `9.5-recipes` | Ficha técnica: insumos e quantidades por produto | preparo intermediário (molho, massa), custo do prato |
| `9.6-sales-depletion` | Baixa do dia = vendido × ficha técnica; refazer o dia substitui a baixa anterior; lista o que foi vendido sem ficha | baixa em tempo real |
| `9.7-replenishment-alerts` | Ponto de reposição por insumo e unidade, lista do que está abaixo e e-mail opcional quando um insumo cruza o ponto | pedido de compra, previsão de consumo |

**Já dá para construir sem resposta nem acesso externo:** todas. A 9.6 usa a venda importada por
arquivo na 10.1.

### Step 10 — Integração Eyemobile

| Stage | Entrega | Fora da Stage |
|---|---|---|
| `10.1-daily-sales-import` | Venda por dia, unidade e produto a partir de um arquivo CSV em modelo nosso; reimportar o dia substitui; totais do dia e do mês. Cria o BC `pos` e a fachada de leitura | gráficos do hub |
| `10.2-eyemobile-adapter` | Cliente da API pública do Eyemobile (vendas, itens, pagamentos, produtos), testado com respostas montadas pela especificação; venda cancelada fica fora e o dia é o da abertura do turno do caixa | gravar CPF, nome ou telefone do cliente |
| `10.3-eyemobile-connection` | Chaves de API cifradas, ligação loja do Eyemobile ↔ unidade e botão "sincronizar", com ADR do armazenamento da credencial | — |
| `10.4-scheduled-sales-sync` | Comando que sincroniza todas as unidades, para o agendador da hospedagem chamar | escolher o agendador (Step 6) |
| `10.5-catalog-import-from-pos` | Trazer os produtos do PDV para o `catalog`, com o código já ligado | — |
| `10.6-eyemobile-live-validation` | Com a chave real, comparar um dia sincronizado com o relatório do Eyemobile e corrigir o adapter | — |

**Já dá para construir sem resposta nem acesso externo:** 10.1 a 10.5. **Espera acesso:** só a 10.6,
que precisa da chave de API do restaurante; o Step não fecha sem ela.

### Step 11 — Pedidos em mesa

| Stage | Entrega | Fora da Stage |
|---|---|---|
| `11.1-ordering-domain` | Mesa, atendimento da mesa (aberto pelo atendente, encerrado na conta), pedido com nome e preço copiados do cardápio, e os estados recebido → em preparo → pronto → entregue, ou cancelado. Cria o BC `ordering` | pagamento, divisão de conta |
| `11.2-ordering-staff-api` | Persistência e rotas da equipe: mesas, QR code por mesa, abrir e encerrar, fila da cozinha | impressora |
| `11.3-digital-menu` | Preço, descrição, ordem no cardápio e "esgotado" por unidade | foto, complementos, promoções |
| `11.4-public-table-ordering` | Rotas sem login pelo código da mesa: ver o cardápio, pedir e acompanhar; só com o atendimento aberto e com limite de requisições. ADR próprio: aqui o restaurante vem do código da mesa, não do token de login (ADR 0.0.0005) | — |
| `11.5-table-orders-to-pos` | Enviar o pedido ao Eyemobile pela fachada de `pos` e repetir o envio que falhou | — |

O tablet na mesa abre a mesma página do QR code; não há Stage própria. **Já dá para construir sem
resposta nem acesso externo:** 11.1 a 11.4. **Espera:** a 11.5 (resposta sobre o papel do
Eyemobile e, para validar, a chave da 10.6).

### Step 12 — Delivery

| Stage | Entrega | Fora da Stage |
|---|---|---|
| `12.1-delivery-domain` | Entregador (nome, telefone, ativo), entrega digitada (cliente, endereço, valor a receber) e os estados pendente → em rota → entregue, ou não entregue. Cria o BC `delivery` | pagamento ao entregador |
| `12.2-delivery-http` | Persistência e rotas de entregadores e entregas por unidade | — |
| `12.3-delivery-runs` | Saída: um entregador, várias entregas na ordem escolhida, com link do Google Maps por parada | cálculo automático da melhor rota |
| `12.4-courier-link` | Página sem login, por link da saída, em que o entregador vê as paradas e marca entregue ou não entregue; o link vence com a saída | rastreamento por GPS |
| `12.5-delivery-orders-from-pos` | Trazer do Eyemobile os pedidos de entrega própria | entrega feita por aplicativo (iFood), que continua no aplicativo; integração direta com o iFood |

**Já dá para construir sem resposta nem acesso externo:** 12.1 a 12.3. **Espera:** 12.4 e 12.5
(respostas do Step) e, para validar a 12.5, a chave da 10.6.

### Step 13 — Auto-cadastro e cobrança

| Stage | Entrega | Fora da Stage |
|---|---|---|
| `13.1-billing-domain` | Plano, assinatura e os estados em teste, ativa, em atraso, suspensa e cancelada; port do provedor de cobrança com fake. Cria o BC `billing` | nota fiscal de serviço |
| `13.2-billing-http` | Persistência e rotas: o dono vê a assinatura, o admin da plataforma marca pagamento recebido por fora | — |
| `13.3-payment-gateway-adapter` | Adapter do provedor escolhido e recebimento dos avisos de pagamento, sem efeito duplicado | guardar número de cartão |
| `13.4-overdue-access-policy` | O que o restaurante em atraso ainda pode fazer, aplicado num ponto só da API | — |
| `13.5-self-signup` | Cadastro público: cria restaurante e dono, confirma o e-mail, registra o aceite dos termos e começa o teste grátis | texto dos termos de uso |
| `13.6-module-settings` | Módulos ligados por restaurante no servidor; hoje a preferência vive no navegador (ADR 0.0.0007 do frontend) | cobrar por módulo |

**Já dá para construir sem resposta nem acesso externo:** 13.1, 13.2, 13.5 e 13.6. **Espera:** a
validação da 13.3 (conta de testes no Asaas, aberta pelo dono da plataforma). A 13.4 foi feita com o
padrão da tabela abaixo, desligada até a resposta sobre atraso.
Abrir o cadastro ao público espera ainda o envio real de e-mail (#171), a hospedagem (6.2)
e os termos de uso.

### O que anda em paralelo

A ordem real é a coluna "Depende de" da Tabela de Stages. Em ondas, cada uma liberada pela
anterior:

| Onda | Stages |
|---|---|
| 1 (já) | `9.1`, `9.2`, `9.3`, `10.1`, `11.1`, `12.1`, `13.1`, `13.6` |
| 2 | `9.4`, `9.5`, `9.7`, `10.2`, `11.2`, `11.3`, `12.2`, `13.2` |
| 3 | `9.6`, `10.3`, `11.4`, `12.3`, `13.3`, `13.4`, `13.5` |
| 4 | `10.4`, `10.5`, `10.6`, `11.5`, `12.4`, `12.5` |

Arquivos que várias delas tocam: `composition_root.py`, `.importlinter`, o mapa papel →
permissões de identity, `migrations/versions/` e o snapshot do OpenAPI. Quem orquestra reserva o
número da migration e cada sessão faz rebase antes do PR. A 9.2 e a 9.3 tocam o mesmo pacote
(`features/inventory/`), em pastas diferentes: a primeira a mergear o cria.

### Premissas da decomposição

| Assunto | Padrão até haver resposta | Se a resposta mudar |
|---|---|---|
| Nota de compra | o gerente sobe o XML | nova Stage de busca na Receita, com certificado digital |
| Ficha técnica | só insumos, sem preparo intermediário | a 9.5 cresce antes de ser aberta |
| Aviso de reposição | lista na tela e e-mail opcional | muda só a 9.7 |
| Acesso ao Eyemobile | arquivo primeiro, API quando houver chave (**decidido pelo dono em 2026-12-28**) | sem API, 10.2 a 10.6, 11.5 e 12.5 saem |
| Quem vê o faturamento | dono, e gerente nas unidades dele | muda só a permissão da 10.1 |
| Pedido em mesa | tela nossa, com envio ao Eyemobile (**decidido pelo dono em 2026-12-28**) | usar o do Eyemobile retira o Step 11 |
| Pedido falso pelo QR code | o atendente abre a mesa | muda 11.1 e 11.4 |
| Pagamento na mesa | no caixa ou na maquininha, como hoje | nova Stage de pagamento |
| Quem entrega | entregadores do próprio restaurante e aplicativo; o módulo cuida só das entregas próprias (**decidido pelo dono em 2026-12-28**) | só iFood retira o Step 12 |
| Origem das entregas | digitadas, depois vindas do Eyemobile | sem Eyemobile, a 12.5 sai |
| Entregador | link no celular, sem login | muda só a 12.4 |
| Preço do SaaS | valor único por unidade, teste de 14 dias | muda a 13.1 |
| Meios de cobrança | um provedor com cartão, Pix e boleto (**decidido pelo dono em 2026-12-28**; a conta no provedor é dele) | muda a 13.3 |
| Atraso | aviso por 7 dias, depois só consulta | muda a 13.4 |

Padrões que não viraram pergunta, por serem reversíveis: dono e gerente mexem em estoque, cardápio e
entregas das suas unidades; qualquer login da unidade opera a fila da cozinha; RH não tem acesso a
esses módulos; com o Eyemobile ligado, vale o preço dele, porque é ele que emite o cupom fiscal.

---

## Lacunas conhecidas

- **Frontend:** este roadmap cobre o backend; o repo `restaurant-hub-frontend` terá roadmap próprio espelhando os Steps 1–8 (telas de login/equipe/editor de escala/calendário/hub). Overview §7. Um Step de produto só fecha com o front correspondente entregue.
- **Steps 9–13:** decompostos com respostas de negócio pendentes; cada uma tem um padrão declarado (§"Steps 9 a 13 — escopo das Stages"). Falta também o material do restaurante: um XML de nota de compra, o relatório de vendas exportado do Eyemobile e as fichas técnicas.
- **Hub dos módulos novos:** o overview §7 pede uma aba do hub por módulo; estoque, vendas, pedidos e entregas ainda não têm Stage para isso, que só cabe depois da 8.2.
- **Formato da imagem da escala** — fechada na 4.7: HTML imprimível do frontend ([ADR 4.7.0001](./adr/4_7_0001-printable-schedule-is-the-frontend-html-page-and-the-email-links-to-my-schedule.md)).
- **Heurística exata do auto-fill** (pesos de justiça, tratamento de empates) — fixada no [ADR 5.1.0001](./adr/5_1_0001-greedy-autofill-judged-by-the-validation-policies.md); Overview §3 dá os requisitos.
- **Retenção/LGPD de dados de ponto** — recomendação de 5 anos em [`attendance.md`](./domain/timeclock/attendance.md) §7, à espera do dono (P2, §10); a 7.2 não guarda dado, quem cria as tabelas é a 7.4.

## Premissas adotadas no Roadmap

- **ROADMAP-1:** bounded contexts nomeados `identity`, `staff`, `scheduling`, `timeclock`, `hub` (código em inglês, CONVENTIONS §1). Justificativa: recorte por subdomínio do overview, um BC por módulo/preocupação. Nota de 2026-12-28 (issue #330): os Steps 9–13 acrescentam `catalog`, `inventory`, `pos`, `ordering`, `delivery` e `billing` (ADR 0.0.0034).
- **ROADMAP-2:** este roadmap governa o repo backend; o frontend tem repo e roadmap próprios espelhando os Steps de produto. Justificativa: decisão do overview (dois repos, padrões do erp-intel-frontend); Stages não podem cruzar repositórios.
- **ROADMAP-3:** multi-tenancy por **row-level `tenant_id`** num único PostgreSQL na v1 (sem schema-per-tenant), mantendo aberta a porta de instância local por restaurante (Step 6/ADR 6.1). Justificativa: menor custo/complexidade para 1 piloto; isolamento reforçado em código + testes.
- **ROADMAP-4:** autenticação por JWT (access+refresh) e hash argon2/bcrypt; detalhes finos no concept da 2.4. Justificativa: padrão maduro para SPA + API.
- **ROADMAP-5:** e-mail via port `EmailSender` compartilhado com adapter free-tier (Resend/Brevo/SendGrid — ASSUM-3) e `ConsoleSender` em dev. Justificativa: overview exige convite/notificação com custo zero.
- **ROADMAP-6:** hub v1 lê por queries agregadas no mesmo Postgres (sem warehouse/eventos). Justificativa: volume do piloto (ASSUM-5) não justifica infra analítica dedicada; port de leitura preserva evolução.
- **ROADMAP-7:** ordem dos Steps 6/7 pode inverter conforme urgência do piloto (deploy antes de ponto ou vice-versa); `depends_on` é a fonte da ordem real.

## Histórico de mudanças do roadmap

| Data | Mudança | Motivo |
|---|---|---|
| 2026-07-10 | Criação inicial (Steps 1–8 decompostos, 9–13 backlog) | Fase 2 do RUNBOOK-INIT-PROJECT |
| 2026-07-12 | Criação da Tabela de Issues (avulsas) | Referenciada por `PROMPT-issue-single-session.md` e pelo PR template, mas inexistente — issue #2 |
| 2026-07-14 | Stage 1.1-bootstrap concluída (`done`); bloco corrigido para o escopo real; Step 1 → `in_progress` | Execução da Stage 1.1 — issue #1 |
| 2026-07-17 | Stage 1.2-ci concluída (`done`); bloco corrigido (nota datada — arquivos reais + ADR); Step 1 → `done` (fundação fechada) | Execução da Stage 1.2 — issue #9 |
| 2026-07-18 | Stage 2.1-identity-domain concluída (`done`); bloco corrigido (nota datada — file-scope e contratos reais); Step 2 → `in_progress` (primeiro código de domínio do projeto) | Execução da Stage 2.1 — issue #17 |
| 2026-07-19 | Stage 2.2-identity-application concluída (`done`); bloco corrigido (nota datada — 6º port `SessionRepository`, file-scope real e consequências para 2.3/2.4) | Execução da Stage 2.2 — issue #20 |
| 2026-07-19 | Stage 2.3-identity-persistence concluída (`done`); bloco corrigido (nota datada — tabela `sessions` e `session_repository` reconciliados do ADR 2.2.0001, `integrity_errors.py`, CI exigindo Postgres real, 5 ADRs) | Execução da Stage 2.3 — issue #22 |
| 2026-07-20 | Stage 2.4-identity-http concluída (`done`); bloco corrigido (nota datada — `decode_access_token` estendendo `TokenIssuer`, use cases de rotação/logout, contract test de segurança, argon2 sem bcrypt, 4 ADRs); primeira superfície de runtime do projeto | Execução da Stage 2.4 — issue #24 |
| 2026-07-20 | Stage 2.5-email-invite concluída (`done`); bloco corrigido (nota datada — 5 divergências: persistência no escopo, 3 use cases, sem adapter real, sem `TokenIssuer`, port em `ports/out/`; 4 ADRs). **Todas as Stages de backend do Step 2 estão `done`; o Step permanece `in_progress`** — falta a contraparte de frontend (regra do §Escopo deste roadmap e §Lacunas conhecidas) | Execução da Stage 2.5 — issue #27 |
| 2026-07-29 | Stage 3.1-staff-domain concluída (`done`); bloco corrigido (nota datada — `.importlinter` modificado com contratos de pureza `staff.domain` e independência identity × staff, `identifiers.py`, placeholders application/adapters, `DayPeriod` co-locado, hierarquia `StaffError` + 8 subclasses; ADRs 3.1.0001–0006); Step 3 → `in_progress` (primeiro código do BC staff) | Execução da Stage 3.1 — issue #32 |
| 2026-08-09 | Stage 3.2-staff-application concluída (`done`); bloco corrigido (nota datada — **quatro** eixos: camada-alvo expandida para o domínio da 3.1, file-scope real, DTOs/erros/use cases/fakes nos contratos introduzidos, `IdGenerator` e `DomainError`/`NotFoundError` nos consumidos). Decisões do sponsor mudaram o ciclo de vida das duas entidades da 3.1 (ADR 3.2.0005 supersede o 3.1.0003; ADR 3.2.0006), e o **ADR 3.2.0007** nasceu na execução, quando a auditoria de testes provou que a interação entre editar e desligar nunca fora especificada | Execução da Stage 3.2 — issue #35 |
| 2026-08-11 | Stage 3.3-staff-persistence concluída (`done`); bloco corrigido (nota datada — **cinco** eixos: migration `0003` e não `0002`, file-scope real incluindo `migrations/env.py`/`tests/conftest.py`/fakes/ports e a **promoção** das suítes de lei para `tests/contract/`, `L-ORD` nos contratos introduzidos, `complexidade_estimada` `S`→`M`, oito `non_goals`). ADRs 3.3.0001–3.3.0007. A auditoria de testes independente encontrou **5 mutações sobreviventes em arquivos com 100% de cobertura de linha e branch** — entre elas o escopo por `employee_id` dos `DELETE` de filha, cuja ausência destruiria dado **cross-tenant** em silêncio; todas fechadas por teste com prova de mutação | Execução da Stage 3.3 — issue #38 |
| 2026-08-12 | Stage 3.4 **cortada em duas** na Fase 3A (issue #40): `3.4-staff-access-scope` (fundação de acesso e escopo, 6 Tasks, sem rota) e **`3.6-staff-http`** (a borda HTTP, 8 Tasks). Motivo: com as três decisões do sponsor sobre os forks F1/F2/F3 e os achados do Checkpoint A, o plano mediu **14 Tasks** — o alarme de CONVENTIONS §6 —, e **7 delas não estavam no bloco original**. A fronteira separa emendar Stage fechada de escrever superfície nova, e faz os dois buracos de acesso fecharem antes de existir rota que os exponha. `3.5` passou a depender de `3.6`; a numeração fora de ordem é legal (número é identidade, ordem é `depends_on`). 8 ADRs (3.4.0001–3.4.0008), cinco governando a 3.4 e três a 3.6. Expansão de camada-alvo para `features/identity` autorizada pelo sponsor | Fase 3A da Stage 3.4 — issue #40 |
| 2026-08-18 | Stage 3.4-staff-access-scope concluída (`done`); bloco **confirmado sem correção estrutural** (primeira do Step 3) e acrescido de nota datada de reconciliação pós-execução: file-scope real de 22 arquivos de `src/`, as fixtures de fechamento do CA20 são **três** e não duas (sem regressão do concept — o DoD fala da categoria; decisão e medições na §7), errata no ADR 3.4.0001 e quatro `[finding]` novos. A Stage fecha o **furo de acesso intra-tenant**: a unidade entrou no endereço do funcionário até a assinatura do port (ADR 3.4.0007), provado nos dois parâmetros da suíte de contrato com um corpo de teste só. A auditoria de testes independente encontrou **2 mutações sobreviventes** em arquivos com 100% de cobertura — as duas da mesma família, lei universal travada num representante estreito —, ambas fechadas com prova de mutação. Nenhuma rota e nenhuma migration | Execução da Stage 3.4 — issue #40 |
| 2026-08-30 | Stage 3.6-staff-http concluída (`done`); bloco **confirmado sem correção estrutural** (as três desatualizações já tinham sido medidas na §1 do concept, antes da execução) e acrescido de nota datada de reconciliação pós-execução: as **16 rotas** de staff sob `/api/v1` ao lado das **10 de identity** (26 operações no OpenAPI), file-scope real de 10 arquivos de `src/` mais `LAYOUT.md` e `overview.md` §10, e nenhuma migration. **Cinco ADRs** — 3.6.0001–3.6.0004 e o **global 0.0.0005** (`bounded_context: transversal`), nascido aqui: o tenant que decide acesso vem do token, sem o qual **nenhuma das 16 rotas era alcançável por nenhum papel**. **Terceira expansão de camada para trás no BC staff** (3.6 → `application` da 3.2, ADR 3.6.0004, com errata na §5.16 do concept da 3.2), registrada como `[finding]` para a retrospectiva do Step 3. A auditoria independente aplicou **~25 mutações** e **3 sobreviveram**, todas em linhas com 100% de cobertura de linha e ramo — autenticar-antes-de-validar travada em 1 rota de 9, `EmptyShiftPreferenceError` sem caminho HTTP e a reincidência de `L-AG3` no tenant vazio do argumento —, as três fechadas por lei quantificada sobre domínio derivado, com prova de mutação. O Step 3 segue `in_progress` (falta a 3.5 e o frontend) | Execução da Stage 3.6 — issue #43 |
| 2026-09-27 | Stage 4.1-scheduling-domain concluída (`done`); bloco acrescido de nota datada de reconciliação pós-execução (nove divergências declaradas no concept §1: file-scope com `.importlinter` e duas varreduras de repositório, quatro entidades com `ShiftBand`, sem evento de publicação, contratos, ADRs 4.1.0007–0012, decisões Q1–Q5 do sponsor, findings para a 4.3); Step 4 → `in_progress` (primeiro código do BC `scheduling`) | Execução da Stage 4.1 — issue #55 |
| 2026-10-19 | Stage 4.2-validation-policies concluída (`done`); bloco **não** recebe nota interna (deslocaria as citações por linha do doc de domínio e dos ADRs 4.1.x): as sete divergências estão no concept §1 — nove políticas (não quatro), file-scope com `errors.py`, dois testes de totalidade e `LAYOUT.md` (`services/` sai de `[planejado]`), `EmployeeFacts` por dados, quatro invariantes do doc que não resistem a mudança de staff (pergunta P para a 4.3), `enabled` em toda política configurável, período de 7 dias exigido no insumo. ADRs 4.2.0001 (função não detida segue o cadastro atual — decisão do sponsor) e 4.2.0002 (insumo do avaliador e identidade da violação); findings para 4.3, 4.5 e 8.1 na §7 do technical | Execução da Stage 4.2 — issue #64 |
| 2026-10-19 | Issue #46 promovida à Stage `2.6-identity-unit-of-work` (Step 2); linha sai da Tabela de Issues | O corpo da issue virou mini-concept (port + ADR, PIPELINE §4.5); Step 2 porque o BC é identity e quatro das cinco dívidas nasceram ali |
| 2026-10-19 | Stage 2.6-identity-unit-of-work concluída (`done`); bloco acrescido de nota datada (revoke → bool, 13 Tasks, renumeração); issues #67 e #68 na Tabela de Issues | Execução da Stage 2.6 — issue #46 |
| 2026-10-19 | Issue **#49** promovida a **Stage `3.7-application-authorization`** (Step 3, BC staff; `depends_on: 3.5-employee-login-link`): a linha sai da Tabela de Issues e entra na de Stages, com bloco próprio. O corpo da issue já se declarava candidato a Stage — exige ADR (forma do guard na application e destino do `AuthorizedScope`), toca os 17 use cases e pede uma propriedade sobre a camada inteira — o litmus de PIPELINE §4.5. Step 3 passa a `3.1 → 3.7` | Promoção da issue #49 |
| 2026-10-19 | Stage 3.7-application-authorization concluída (`done`); bloco acrescido de nota datada de reconciliação pós-execução. Os 17 use cases de staff autorizam o alvo do próprio command pelo `AccessGuard` injetado antes de qualquer outra instrução; a borda HTTP segue autorizando (defesa em profundidade) e nenhuma faixa muda (`tests/e2e/` intocado). ADR 3.7.0001; supersessão parcial datada em 3.2.0002, 3.4.0001 e 3.6.0004; errata no concept 3.2 §5.16. 13 mutações reais na auditoria independente, todas mortas | Execução da Stage 3.7 — issue #49 |
| 2026-11-01 | Issue **#60** promovida a **Stage `3.8-termination-access-scope`** (Step 3, BC staff; `depends_on: 3.5-employee-login-link`) e concluída (`done`): a linha sai da Tabela de Issues e entra na de Stages, com bloco próprio e nota datada de fechamento. Executada como `3.7` em paralelo à #49; **renumerada para 3.8** no rebase sobre o #71, que ficou com o número (pasta, ADR 3.8.0001, workforce §3.8, nota no ADR 3.5.0003). A aresta do grafo vai na mesma linha da 3.7; as citações por linha deslocadas pelo bloco (+48 a partir do Step 4, +1 na tabela de Stages) acompanham — as do #70 seguem com a #79. Step 3 passa a `3.1 → 3.8` | Execução da Stage 3.8 — issue #60 |
| 2026-11-02 | Issue **#48** promovida a **Stage `3.9-error-hierarchy`** (Step 3, BC shared; `depends_on: 3.6-staff-http, 4.3-scheduling-application`, #45): a linha sai da Tabela de Issues e entra na de Stages, com bloco próprio. Supersede o ADR 2.2.0003 e pede uma propriedade sobre a hierarquia inteira dos três BCs (detector de protocolo) — o litmus de PIPELINE §4.5. Step 3 passa a `3.1 → 3.9` | Promoção da issue #48 |
| 2026-11-02 | Stage 3.9-error-hierarchy concluída (`done`); bloco acrescido de nota datada de fechamento. Uma raiz por significado (`DomainError` × `ApplicationError`, de volta em `shared/application`), status só pelo mapa do adapter, `NotFoundError` removida, regra 11 do `check_layout.py`. ADR 3.9.0001 supera o 2.2.0003, com supersessão parcial datada em 2.3.0003, 2.4.0001 e 3.4.0002; `LAYOUT.md` §2–§4 emendado. Nenhuma faixa nem corpo muda (`tests/e2e/` só perde a sonda 404 do smoke) | Execução da Stage 3.9 — issue #48 |
| 2026-11-02 | Issue #30 concluída (`done`): `docs/domain/identity/tenancy-and-access.md` `accepted` — backfill do gate de domínio do Step 2, consolidando os ADRs de identity sem regra nova (lacunas e achados declarados no doc). **O Step 2 permanece `in_progress`**: o gate de domínio deixa de ser pendência, mas falta a contraparte de frontend (§Escopo deste roadmap; §"Lacunas conhecidas" › "Frontend") e o relatório do Step | Execução da issue #30 |
| 2026-11-09 | Issue #115 concluída (`done`) com a decisão no ADR 0.0.0020: identity adota o formato da 3.7 nos quatro use cases que agem em nome de ator, e a regra passa a transversal (gatilho do ADR 4.3.0002 §5). Nova **Stage `2.7-identity-application-authorization`** (Step 2, BC identity, `draft`; `depends_on: 3.7-application-authorization`, mais #170 na tabela por arquivos em comum). Step 2 passa a `2.1 → 2.7` | Execução da issue #115 |
| 2026-11-09 | Issue **#106** promovida a **Stage `4.8-scheduling-settings`** (Step 4, BC scheduling; `depends_on: 4.5-scheduling-http`): linha na Tabela de Stages, nó e aresta no grafo, bloco próprio com os requisitos do concept 4.3 §13; Step 4 passa a 4.1 → 4.8. A linha da #106 fica na Tabela de Issues como `done`, apontando a Stage | O corpo pedia um concept (regra nova de transição do calendário e método de escrita no port, PIPELINE §4.5); alargar a 4.5 misturaria camada-alvo e fatia vertical (PIPELINE §4.2 #1) — issue #106 |
| 2026-11-09 | Issue **#41** promovida a **Stage `3.11-job-function-unit-enablement`** (Step 3, BC staff; `depends_on: 3.7-application-authorization, 3.9-error-hierarchy`): a linha sai da Tabela de Issues e entra na de Stages, com bloco próprio. O corpo pede concept (invariante do conjunto de unidades, leis do port revisadas, regra da cópia entre unidades com ADR, unicidade do nome) e toca modelo de dados com migration — o litmus de PIPELINE §4.5. Número conferido livre em develop, nas branches remotas e nas worktrees abertas (a #106 cria a 4.8). Step 3 passa a `3.1 → 3.11` | Promoção da issue #41 |
| 2026-11-16 | Stage `3.11-job-function-unit-enablement` concluída (`done`): função de trabalho com habilitação por unidade (todas ou conjunto), listagem por unidade, alteração das unidades com guarda do estreitamento e a invariante funcionário × unidade em criar, atribuir e copiar (ADRs 3.11.0001 e 3.11.0002, migration `0005`); bloco acrescido de nota datada de fechamento. Auditoria do PR #188: findings sem pouso viraram as issues #206–#210 | Fechamento da Stage 3.11 (issue #41, PR #188) |
| 2026-11-16 | Stage 2.7-identity-application-authorization concluída (`done`); bloco acrescido de nota datada de fechamento. Os cinco use cases de identity que agem por um ator (`ProvisionRestaurant`, `CreateUnit`, `CreateUser`, `InviteUser` e o novo `InviteOwner`) autorizam o alvo do próprio command antes de qualquer outra instrução, pelo port `ActionAuthorizer`; a borda HTTP segue autorizando e nenhuma faixa muda (`tests/e2e/` intocado); a fachada só provisiona `employee`. ADR 2.7.0001, notas datadas em 2.4.0003, 0.0.0014, 0.0.0018, 3.5.0001 e 0.0.0020. Issue #205 aberta para as cinco cópias da emissão do token. **O Step 2 permanece `in_progress`** (frontend) | Execução da Stage 2.7 — issue #184 |
| 2026-11-23 | Stage `3.10-login-link-management` concluída (`done`): vincular conta existente, trocar e desvincular o login de um registro, com escritas condicionais, o ponto único da regra de fim de vínculo e a consulta de conta por e-mail na fachada de identity; bloco acrescido de nota datada. Issues #241, #242 e #243 registradas | Execução da Stage 3.10 — issue #218 |
| 2026-12-12 | Seção "Detalhamento por Step" arquivada em `docs/_arquivo/roadmap-detalhamento-por-step.md` (de 186 KB para 51 KB); ficam as tabelas de Steps, Stages e Issues | Braço econômico do harness trazido do food-intel — issue #279, ADR 0.0.0027 |
| 2026-12-28 | Steps 9–13 decompostos em 29 Stages em `draft` (9.1 → 13.6), com escopo, ondas de paralelismo e premissas; seis bounded contexts declarados e ADR 0.0.0034 (dono de cada dado). ASSUM-2 respondida em parte: a API do Eyemobile é pública e documentada, falta a chave do restaurante | Decomposição pedida na issue #330 |
| 2026-12-28 | Stage `9.1-catalog-products` concluída (`done`): BC `catalog` com produto (nome, grupo, ativo, código no PDV), rotas de cadastro, edição e lista, fachada de leitura e permissão `manage_products` (ADRs 9.1.0001 e 9.1.0002, migration `0013`). Step 9 passa a `in_progress` | Execução da Stage 9.1 — issue #340 |
| 2026-12-28 | Stage `9.2-inventory-ledger` concluída (`done`): cria o BC `inventory` com insumos, livro de lançamentos só de acréscimo, contagem, estorno e saldo por unidade; doc de domínio `inventory/stock-ledger.md`, ADRs 9.2.0001 e 9.2.0002 | Execução da Stage 9.2 — issue #341 |
| 2026-12-28 | Stage `10.1-daily-sales-import` concluída (`done`): cria o BC `pos` com a venda do dia por unidade e código do PDV, importada de um CSV em modelo nosso; reimportar o dia substitui; totais do dia e do mês, fachada de leitura e permissão `manage_sales` (ADRs 10.1.0001 a 10.1.0003, migration `0016`); doc de domínio `pos/daily-sales.md` | Execução da Stage 10.1 — issue #353 |
| 2026-12-28 | Stage `11.3-digital-menu` concluída (`done`): preço, descrição, ordem e "no cardápio" por produto, esgotado por unidade, rotas da equipe, `CatalogReadFacade.read_unit_menu` e a permissão `operate_menu`; doc de domínio `catalog/menu.md`, ADRs 11.3.0001 e 11.3.0002, migration `0021`. Step 11 passa a `in_progress` | Execução da Stage 11.3 — issue #360 |
| 2026-12-28 | Stage `11.1-ordering-domain` concluída (`done`): cria o BC `ordering` com mesa, atendimento e pedido (domínio, dez use cases e os ports), doc de domínio `ordering/table-orders.md` e as permissões `operate_ordering` e `manage_tables` (ADRs 11.1.0001 e 11.1.0002). Step 11 passa a `in_progress` | Execução da Stage 11.1 — issue #354 |
| 2026-12-28 | Stage `11.2-ordering-staff-api` concluída (`done`): persistência de `ordering` (migration `0017`), dez rotas da equipe sob `/units/{unit_id}`, `AccessGuard` sobre a fachada de identity e o cardápio provisório que devolve o nome e o preço do pedido (ADR 11.2.0001) | Execução da Stage 11.2 — issue #354 |
| 2026-12-28 | Stage `13.1-billing-domain` concluída (`done`): cria o BC `billing` com plano, assinatura, período e pagamento, o estado calculado pelas datas, a fachada de leitura do estado e o port do provedor de cobrança (cartão, Pix e boleto) com fake e leis; doc de domínio `billing/subscription.md`, ADRs 13.1.0001 a 13.1.0003. Step 13 passa a `in_progress` | Execução da Stage 13.1 — issue #356 |
| 2026-12-28 | Stage `13.2-billing-http` concluída (`done`): o dono vê a assinatura, o admin da plataforma lista todas e marca pagamento recebido por fora, com o período pago no endereço; migration `0019` sem preencher linha para quem já existia, `IdentityRestaurantFacade` em identity e preço só por configuração; ADR 13.2.0001 | Execução da Stage 13.2 — issue #356 |
| 2026-12-28 | Stage `12.1-delivery-domain` concluída (`done`): cria o BC `delivery` com entregador e entrega da unidade, transições de estado sob versão e prazo de guarda de 90 dias para o dado do cliente; doc de domínio `delivery/own-deliveries.md`, ADRs 12.1.0001 e 12.1.0002 | Execução da Stage 12.1 — issue #355 |
| 2026-12-28 | Stage `12.2-delivery-http` concluída (`done`): persistência (`0018_delivery`), rotas de entregadores e entregas por unidade, permissão `manage_deliveries` e comando que apaga o dado de cliente vencido; ADR 12.2.0001 | Execução da Stage 12.2 — issue #355 |
| 2026-12-28 | Stage `9.3-nfe-xml-reader` concluída (`done`): port `InvoiceReader` e adapter que lê o XML da NF-e 4.00 como entrada hostil (`defusedxml` sem DTD, limite de 1 MiB) e só aceita nota de venda autorizada (ADR 9.3.0001) | Execução da Stage 9.3 — issue #352 |
| 2026-12-28 | Stage `9.4-invoice-receiving` concluída (`done`): prévia, ligação do item do fornecedor ao insumo com fator lembrado por unidade, entrada da nota inteira uma vez no restaurante e estorno da nota inteira (ADRs 9.4.0001 e 9.4.0002, migration `0015`); doc de domínio `inventory/stock-ledger.md` §8 | Execução da Stage 9.4 — issue #352 |
| 2026-12-28 | Stage `13.6-module-settings` concluída (`done`): módulos ligados por restaurante em `identity`, com leitura por todo papel, troca só pelo dono sobre a versão esperada e default no código; migration `0023` e ADR 13.6.0001 | Execução da Stage 13.6 — issue #358 |
| 2026-12-28 | Stage `9.5-recipes` concluída (`done`): ficha técnica por produto em `inventory`, gravada inteira sob versão, lista dos produtos ativos sem ficha, cálculo do consumo pela venda e recusa de apagar insumo em ficha; o produto vem da fachada de `catalog`; doc de domínio `inventory/recipes.md`, ADR 9.5.0001, migration `0022` | Execução da Stage 9.5 — issue #359 |
| 2026-12-28 | Stage `13.5-self-signup` concluída (`done`): cadastro público em `POST /signups`, desligado por padrão, que só cria restaurante, dono e teste de 14 dias quando o dono confirma o e-mail; mesma resposta com ou sem conta, limite de tentativas por endereço e por e-mail, aceite dos termos com versão e instante; migration `0024`, `IdentitySignupFacade` em identity e ADRs 13.5.0001 e 13.5.0002. Falta a tela | Execução da Stage 13.5 — issue #367 |
| 2026-12-28 | Stage `13.3-payment-gateway-adapter` concluída (`done`), **faltando a validação com a conta real do Asaas**: o dono pede a cobrança do período por cartão, Pix ou boleto e paga na página do provedor; o aviso de pagamento é autenticado pelo token e conferido no provedor antes de estender a assinatura; sem credencial a rota do aviso não existe e o admin segue marcando; migration `0025`. O que só a conta prova está em `billing/subscription.md` §7. ADRs 13.3.0001 (substitui o 13.1.0003) e 13.3.0002 | Execução da Stage 13.3 — issue #369 |
| 2026-12-28 | Stage `13.4-overdue-access-policy` concluída (`done`): com o bloqueio ligado (`BILLING_BLOCKS_WRITES`, desligado de fábrica), o restaurante suspenso ou cancelado só consulta; uma porta única por método HTTP sobre todos os routers, lista curta de exceções e teste que cobra rota nova; `GET /subscription` traz `read_only` e `read_only_from`; ADR 13.4.0001 | Execução da Stage 13.4 — issue #368 |
| 2026-12-28 | Stage `10.2-eyemobile-adapter` concluída (`done`): port `SalesFeed` e cliente da API pública do Eyemobile (lojas, produtos e vendas por dia do turno), testado contra um servidor falso montado pela especificação 1.10.0; suposições num módulo só e lista do que falta provar com a chave na 10.6 (ADR 10.2.0001). Step 10 passa a `in_progress` | Execução da Stage 10.2 — issue #372 |
| 2026-12-28 | Stage `10.3-eyemobile-connection` concluída (`done`): chaves do PDV cifradas por restaurante (ADR 10.3.0001), loja do Eyemobile por unidade, sincronização manual de até 7 dias pelo caminho do arquivo e permissão `manage_pos_connection` só do dono (ADR 10.3.0002), migration `0026`; dependência `cryptography` | Execução da Stage 10.3 — issue #372 |
| 2026-12-28 | Stage `12.3-delivery-runs` concluída (`done`): saída de um entregador com paradas em ordem, montagem que se reordena até sair, desfecho por parada, link do mapa só com o endereço e nova tentativa da não entregue; as rotas da entrega sozinha passam pela saída (ADR 12.3.0001, migration `0028`) | Execução da Stage 12.3 — issue #386 |
| 2026-12-28 | Stage `11.4-public-table-ordering` concluída (`done`): cardápio, pedido e acompanhamento sem login pelo código da mesa, só no atendimento aberto, com chave de envio, limite por mesa e por origem e módulo desligado fechando a rota; nome e preço de todo pedido vêm do cardápio; migration `0030` e ADR 11.4.0001 | Execução da Stage 11.4 — issue #385 |
| 2026-12-28 | Stage `9.6-sales-depletion` concluída (`done`): baixa do dia por unidade (vendido × ficha técnica), refeita por comparação e sem somar, contagem posterior encerra o insumo naquele dia, lista do vendido que não baixou; a venda vem da fachada de `pos` e o fuso, da de `identity`; doc de domínio `inventory/stock-ledger.md` §9, ADR 9.6.0001, migration `0027` | Execução da Stage 9.6 — issue #383 |
| 2026-12-28 | Stage `9.7-replenishment-alerts` concluída (`done`): ponto de reposição por insumo e unidade, lista do que está no ponto ou abaixo e e-mail por cruzamento, desligado de início e ligado por pessoa; o cruzamento sai da única porta de escrita do livro, depois do commit; `IdentityAudienceFacade` em identity; doc de domínio `inventory/replenishment.md`, ADR 9.7.0001, migration `0029` | Execução da Stage 9.7 — issue #384 |
| 2026-12-28 | Stage `10.4-scheduled-sales-sync` concluída (`done`): `python -m restaurant_hub.cli sync-sales` relê os sete dias até ontem de todas as unidades ligadas, sem trocar a venda enviada por arquivo, e `sync-timeclock` faz o mesmo papel para os relógios; a falha de uma unidade não impede as outras (ADR 10.4.0001). Falta o agendador, da Stage 6.2 | Execução da Stage 10.4 — issue #400 |
| 2026-12-28 | Stage `10.5-catalog-import-from-pos` concluída (`done`): prévia e confirmação em `/products/pos-import`, que cadastram os produtos do PDV ou ligam o código aos que já existem, sem trocar nome, grupo nem código; `PosProductFacade` em pos (ADR 10.5.0001). Falta a tela | Execução da Stage 10.5 — issue #400 |
| 2026-12-29 | Stage `12.4-courier-link` concluída (`done`): link por saída, guardado só como impressão digital, que abre sem login as paradas e marca o desfecho até a saída encerrar; repetição do mesmo desfecho sem erro, limite por origem e por saída, e o restaurante suspenso termina o que já está na rua; o limitador passa a `shared`; ADR 12.4.0001, migration `0032` | Execução da Stage 12.4 — issue #407 |
| 2026-12-29 | Stage `12.5-delivery-orders-from-pos` concluída (`done`), **faltando a validação com a chave real, da 10.6**: `POST /units/{unit_id}/deliveries/pos-import` traz os pedidos de entrega própria de hoje ou de ontem, uma vez cada, sem desfazer o que foi feito aqui; a venda cancelada no PDV encerra a pendente e só avisa da que saiu; `PosDeliveryOrderFacade` em pos (ADR 12.5.0001, migration `0034`). Falta a tela | Execução da Stage 12.5 — issue #415 |
| 2026-12-29 | Stage `11.5-table-orders-to-pos` concluída (`done`): o Eyemobile tem `POST /orders`, então o pedido da mesa vai ao PDV pelo comando `send-table-orders`; repete só o que com certeza não entrou, e a resposta perdida, o item sem código e o cancelado já enviado aparecem para a equipe com o que fazer; nasce desligado até a 10.6 (ADR 11.5.0001, migration `0033`). Faltam a tela e o agendador | Execução da Stage 11.5 — issue #414 |
| 2026-12-29 | Issue #425 concluída: limite de tentativas no login e no pedido de redefinição de senha, senha nova de 12 a 128 caracteres em todo caminho que a cria, texto que o banco não guarda responde 422 ou como valor desconhecido, e `GET /signups/availability` (ADR 0.0.0038). Falta a tela ler a disponibilidade | Execução da issue #425 |
| 2026-12-29 | Issue #437 concluída: a conta tem nome opcional, trocado em `PUT /me/name`; o histórico do estoque, as notas de compra, os pedidos da mesa e a venda do dia dizem o nome de quem lançou, numa leitura por página pela `IdentityAccountNameFacade`; criar entrega e entregador aceita a chave do envio (ADR 0.0.0039, notas nos ADRs 12.1.0001 e 13.5.0001, migrations `0036` e `0037`). Faltam as telas | Execução da issue #437 |
| 2026-12-29 | Issue #451 concluída, e com ela a #172: a plataforma corrige o e-mail do dono que ainda não definiu a senha e vê os donos de cada restaurante; quem poderia criar a conta gera um novo link em mãos (ADR 0.0.0040); o dono renomeia a unidade; todo texto e toda lista de pedido têm teto, cobrado por um teste que percorre as rotas (ADR 0.0.0041). Com as telas | Execução da issue #451 |
| 2026-12-29 | Issue #456 concluída: `GET /units/{u}/sales-depletions/{day}` traz `depleted_by_name` (ADR 0.0.0039, emenda do §5), e a tela "Baixa do dia" deixa de ler a lista de usuários | Execução da issue #456 |

## Próxima revisão de roadmap

- **Quando:** ao fechar a Stage atualmente em `in_progress`, ou no máximo a cada 30 dias.
- **O que revisar:** Steps/Stages em `draft` ainda fazem sentido? Surgiu nova Stage? Alguma dependência mudou? Step 6/7 devem inverter? Alguma resposta de negócio dos Steps 9–13 mudou uma premissa?
