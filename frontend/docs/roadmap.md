---
title: Roadmap — restaurant-hub-frontend
description: Steps de produto espelhados do roadmap do backend, com o estado de cada um no frontend (tela pronta contra a API real, tela em prévia contra o mock, ou só descrita)
when-use: Antes de iniciar uma Stage do frontend; ao fechar uma Stage do backend que promove uma rota de prevista a real
status: in_progress
created_at: 2026-11-09
updated_at: 2026-12-29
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
| 2 | Restaurante e acesso | in_progress | **live**: login, redefinição e definição de senha, provisionar restaurante + dono, convidar dono, criar unidade (com fuso), criar/convidar usuário (papéis concedíveis do mapa real), conta e unidades da sessão pelo `GET /me` (Stage 2.1), lista de usuários com edição de papel e unidades e troca do fuso da unidade (issue #342), desativar e reativar conta (issue #361), lista de restaurantes com os donos, correção do e-mail do convite, novo link em mãos e renomear unidade (issue #451) | — |
| 3 | Equipe da unidade | backend: 3.10 e 3.11 entregues | **live** (Stage 3.1): funções por unidade (criar, habilitar, renomear/apagar com alcance), funcionários (cadastro, jornada, preferência, indisponibilidades, desligar/recontratar, copiar, apagar, criar login), vínculo de login (vincular, trocar, desvincular) | lacuna #10 |
| 4 | Escala manual publicável | in_progress (4.5 a 4.8 entregues; fechar o Step é do roadmap do backend) | **live** (Stages 3.1 e 4.1): tela única de Escala (dia/semana/mês) editável no cartão do dia, com avaliação ao vivo e aceite de avisos, rascunho por semana no navegador, copiar a semana anterior, publicar, impressão em A4 (a entrega da 4.7, issue #325), minha escala (por unidade; destino do link do e-mail de publicação); configuração de calendário, validações e e-mail de publicação, editável pelo dono e em somente leitura para gerente e RH, com a semana de todo papel calculada pela configuração real (4.8 e 4.6, issues #316 e #319) | #194 do backend antes do piloto |
| 5 | Auto-preenchimento | in_progress (5.1 e 5.2 entregues; fechar o Step é do roadmap do backend) | **live** (issue #361): proposta do servidor com o motivo de cada vaga sem solução, aplicada no lote do editor e publicada como qualquer alteração | — |
| 6 | Implantação piloto | not_started | build estático pronto; falta hospedagem, CSP e `APP_BASE_URL` | Stage do front de deploy (a abrir junto com a 6.2) |
| 7 | Ponto (Control iD) | in_progress (7.1 a 7.5 entregues; fechar o Step é do roadmap do backend) | **live** (issue #421): leitura do relógio pelo botão, previsto × realizado com o que ainda não se sabe, ligação de cada pessoa do relógio ao funcionário, tolerâncias (dono) | relógio real do piloto configurado no servidor |
| 8 | Hub v1 | in_progress (8.1 e 8.2 entregues; fechar o Step é do roadmap do backend) | **live** (issue #421): painéis por unidade e Unidade Geral (o gerente, das unidades dele), com o que falta saber de cada unidade | — |
| 9 | Estoque de insumos | in_progress (9.1 a 9.7 entregues) | **live** (issues #365, #389 e #408): estoque da unidade (saldo, busca, entrada, perda, contagem, histórico com quem e quando, estorno), contagem no celular, cadastro de insumos (renomear é do dono) e produtos (nome, grupo, código do caixa, desativar e reativar), ficha técnica com aviso de edição simultânea e filtro dos sem ficha, nota de compra pelo XML (conferência, item ligado a insumo com conversão, entrada, lista e estorno), baixa da venda do dia (prévia, refazer que substitui, o que ficou de fora com o caminho para resolver) e reposição (ponto por insumo e unidade, lista do que falta, aviso por e-mail de cada pessoa) | fechar o Step é do roadmap do backend |
| 10 | Integração Eyemobile | in_progress (10.1 a 10.3 entregues) | **live** (issue #402): vendas da unidade por dia e no mês (dia com venda, sem venda e não importado), o dia aberto com o que não tem produto ligado, importação por arquivo com modelo, conferência do que se substitui e as linhas a corrigir; chaves do Eyemobile e loja de cada unidade (dono) e sincronização de até 7 dias (dono e gerente); trazer os produtos do Eyemobile para o cadastro (issue #422) | backend 10.6 (validação com a conta real) |
| 11 | Pedidos em mesa | in_progress (11.1 a 11.5 entregues) | **live** (issues #391 e #420): mesas da unidade (criar, renomear, desativar, QR code imprimível e a troca dele), atendimento (abrir, lançar pelo cardápio, cancelar, encerrar com a conta) e fila da cozinha, também em tela fixa; edição do cardápio (preço, descrição, ordem, o que aparece) e esgotado por unidade; página do cliente na mesa, sem login: cardápio, pedido e acompanhamento; lista dos pedidos que não chegaram ao caixa (issue #444), com aviso nas mesas e na cozinha; o módulo nasce desligado e é ligado no servidor | backend 10.6, para ligar o envio ao caixa |
| 12 | Delivery | in_progress (12.1 a 12.4 entregues) | **live** (issue #409): entregadores da unidade (cadastrar, corrigir, desativar, reativar), entregas do dia com filtro por estado (digitar, corrigir, cancelar, marcar o desfecho), saídas (montar e reordenar por toque ou teclado, sair, desfecho por parada com quem marcou, valor somado, mapa) e o link do entregador (gerar, trocar, revogar, copiar, mandar pelo WhatsApp) | backend 12.5; frontend 12.2 |
| 13 | Auto-cadastro e cobrança | in_progress (13.1 a 13.6 entregues; fechar o Step é do roadmap do backend) | **live** (issue #401): módulos ligados no servidor; assinatura do dono com a cobrança pela página do provedor, lista do admin com o pagamento recebido por fora, aviso de atraso e de só consulta; cadastro público com confirmação por e-mail, oferecido só quando o servidor diz que está aberto (issue #438) | texto dos termos de uso, preço e provedor de pagamento (configuração do servidor) |

## Tabela de Stages

| Stage | Título | Status | Depende de |
|---|---|---|---|
| `1.1-spa-v1` | SPA v1: fundação + todas as telas (reais e em prévia) — [concept](stages/1.1-spa-v1/concept.md), [technical](stages/1.1-spa-v1/technical.md) | done | backend `df6147c` |
| `3.1-backend-live-contract` | SPA ligada ao backend real: 3.10, 3.11, fuso e as 7 rotas da 4.5 promovidas; validada em modo live — [concept](stages/3.1-backend-live-contract/concept.md), [technical](stages/3.1-backend-live-contract/technical.md) | done | backend `211d02be` |
| `2.1-workspace-from-api` | Unidades da sessão pelo `GET /me`: diretório local removido, "minha escala" só nas unidades do servidor; validada em modo live por roteiro versionado — [concept](stages/2.1-workspace-from-api/concept.md), [technical](stages/2.1-workspace-from-api/technical.md) | done | backend `294d3463` |
| `4.1-single-schedule-screen` | Tela única de Escala editável na semana: turno → função → funcionário no cartão do dia, rascunho por semana, copiar a semana anterior; saem a lista, a leitura e o editor por semana — [concept](stages/4.1-single-schedule-screen/concept.md) | done | backend 4.5 |
| `9.1-inventory-screens` | Insumos, lançamentos, contagem e saldo da unidade (issue #365) | done | backend 9.2 |
| `9.2-catalog-and-recipe-screens` | Produtos (issue #365) e ficha técnica (issue #389) | done | backend 9.1 e 9.5 |
| `9.3-invoice-receiving-screen` | Subir o XML da nota e ligar os itens aos insumos (issue #389) | done | backend 9.4 |
| `9.4-depletion-and-replenishment-screens` | Baixa do dia, vendidos sem ficha e insumos a repor (issue #408) | done | backend 9.6 e 9.7 |
| `10.1-sales-screens` | Importar a venda por arquivo; totais do dia e do mês (issue #402) | done | backend 10.1 |
| `10.2-eyemobile-connection-screen` | Conectar o Eyemobile e sincronizar (issue #402); trazer os produtos é a 10.3 | done | backend 10.3 |
| `10.3-product-import-screen` | Trazer os produtos do Eyemobile para o cadastro: prévia, conferência e o que ficou de fora (issue #422) | done | backend 10.5 |
| `11.1-tables-and-kitchen-screens` | Mesas, QR code, abrir e encerrar, fila da cozinha (issue #391) — [ADR 11.1.0001](adr/11_1_0001-table-qr-code-address.md) | done | backend 11.2 |
| `11.2-public-table-page` | Página do cliente (celular ou tablet) e edição do cardápio (issue #420) — [ADR 11.2.0001](adr/11_2_0001-table-page-is-a-separate-root.md) | done | backend 11.3 e 11.4 |
| `12.1-delivery-screens` | Entregadores, entregas, saídas e o link do entregador (issue #409) | done | backend 12.2, 12.3 e 12.4 |
| `12.2-courier-page` | Página do entregador aberta por link (issue #422) — [ADR 12.2.0001](adr/12_2_0001-courier-page-is-a-separate-root.md) | done | backend 12.4 |
| `13.1-subscription-screens` | Assinatura do restaurante, para o dono e para o admin, e o aviso do restaurante que só consulta (issue #401) | done | backend 13.2, 13.3 e 13.4 |
| `13.2-self-signup-and-onboarding` | Cadastro público e lista guiada dos primeiros passos (issue #401); o texto dos termos de uso está pendente em `/termos` | done | backend 13.5 |
| `13.3-module-settings-live` | Módulos ligados lidos e gravados no servidor (issue #401) | done | backend 13.6 |

> **Deriva do contrato:** resolvida pela Stage 2.1 (issue #9) — snapshot regravado do backend `294d3463`
> (40 operações; a única diferença para `211d02be` é `GET /me`).

> **Steps 9 a 13** (issue #330): escopo, ondas e premissas no
> [roadmap do backend](../../backend/docs/roadmap.md), seção "Steps 9 a 13 — escopo das Stages". Cada
> Stage do frontend espera só a rota da Stage do backend indicada. A primeira de cada Step também
> atualiza a página do módulo (`src/features/modules/content.ts` e `src/entities/modules/catalog.ts`),
> que até lá diz "Ainda não decomposto no backend".

**Legenda de status (Stage):** `draft`, `in_progress`, `review`, `done`, `archived`.

## Próximas Stages (a abrir)

Cada uma é disparada por um evento do backend ou do piloto — não têm data.

| Gatilho | Stage do frontend | O que muda |
|---|---|---|
| Backend entrega a listagem de restaurantes | `2.x-…` | a lista de restaurantes passa a `live` (a de usuários passou pela issue #342) |
| Stage 6.2 do backend | `6.x-frontend-deploy` | hospedagem do build, CSP, `VITE_API_BASE_URL`/`APP_BASE_URL`, CORS restrito |
| Feedback do piloto | Stages de UX | o critério de sucesso do produto é o feedback dos usuários (overview §4) |
| Primeiro uso em produção | `1.x-e2e-browser` | testes de ponta a ponta em navegador real (Playwright) contra o backend |

## Débitos conhecidos do frontend

| Débito | Onde | Quita quando |
|---|---|---|
| Refresh token em storage legível por script | ADR 0.0.0006 | pedido #6 ao backend |
| O mock de escala é uma aproximação da application do backend (códigos de erro derivados do texto) | `stages/3.1-backend-live-contract/technical.md` §5 | — (o contrato já é o real; o mock segue como oráculo de teste) |
| Sem suíte e2e em navegador; há roteiros live versionados por Stage (`scripts/live-smoke/`, desde a 2.1; o passeio por papel da 3.1 virou `roles.mjs`, issue #293 do monorepo) | issue #6 | Stage `1.x-e2e-browser` |
