# Validação live por papel

Roteiros de validação de Stage contra o **backend real** (`VITE_USE_MOCK=false`). Não entram no CI
nem no build: exigem backend, Postgres e um Chrome instalado. Cada verificação sai como `OK`,
`FALHOU <motivo>` ou `PULADO <motivo>`; com `--out` a saída vai também para um arquivo, que o
technical da Stage cita.

| Roteiro | Como roda | O que confere |
|---|---|---|
| `roles.mjs` | `npm run smoke:live -- --out <arquivo>` | sem login: cadastro público (o login só aponta para ele quando está aberto), termos e confirmação sem token; não envia cadastro. Por papel (admin da plataforma, dono, gerente, RH, funcionária): login pela tela, início, menu lateral (o que aparece e o que some), seletor de unidade, "Novo funcionário" na equipe, "Nova função" em funções, "Adicionar turno" na escala (dono e gerente sim, RH não), "Preencher automaticamente" com a proposta do servidor (dono e gerente; não aplica), estoque (saldo da rota real, histórico, "Renomear" só para o dono, contagem com um campo por insumo; não lança nada), notas de compra (lista da rota real), baixa do dia (o dia da rota real, importado ou não; não baixa nada), reposição (lista e aviso da rota real; não grava nada), produtos (lista da rota real), ficha técnica (abre), os dois negados pela URL a quem não os alcança, mesas ("Nova mesa" só para dono e gerente), QR codes (negados pela URL a quem não cadastra mesa) e cozinha (fila da rota real; não abre mesa nem lança pedido), vendas (dias do mês, um dia aberto e a tela de importar; não envia arquivo), entregas (o dia de hoje e os entregadores; negadas pela URL ao RH; não digita entrega), Eyemobile em Configurações (só o dono; não grava chave), ponto (semana da rota real ou o que falta para ela aparecer; não sincroniza), hub da unidade e Unidade Geral (negado pela URL a RH e funcionária), tolerâncias do ponto (só o dono; não grava), minha escala (o admin recebe "Acesso negado"), restaurantes da plataforma (lista da rota real, só o admin), seções de Configurações, seção negada aberta pela URL, usuários (lista da rota real, a própria conta sem edição, "Desativar" para dono e RH e não para o gerente; não desativa ninguém), unidades (dono renomeia e troca o fuso; não grava), configuração da escala (dono edita; gerente, RH e funcionária em somente leitura), "Verificar o servidor" em Sistema e API, nenhum 403 da API e console sem erro |
| `invoice-and-recipe.mjs` | `node scripts/live-smoke/invoice-and-recipe.mjs` | o caminho completo da nota de compra e da ficha técnica, em largura de celular, com XML **fictício** (`src/test/nfe.ts`). **Grava** no restaurante da conta: use um de teste. Variáveis no cabeçalho do arquivo |
| `table-orders.mjs` | `node scripts/live-smoke/table-orders.mjs --out <arquivo>` | mesas, pedidos e cozinha com o dono e a funcionária ao mesmo tempo, cada um no seu navegador (Stage 11.1): módulo desligado e ligado, abrir a mesma mesa, pedido no celular de 375 px, encerrar com pendência, versão velha na cozinha, queda de rede, tela fixa, troca do QR code. **Grava**: liga "Pedidos em mesa", cadastra um produto com preço se o cardápio estiver vazio e deixa uma mesa desativada. Precisa de `API_URL`; `--shots <pasta>` guarda as telas |
| `courier-run.mjs` | `node scripts/live-smoke/courier-run.mjs --out <arquivo>` | a página do entregador num celular de 375 px (Stage 12.2): saída em montagem e em rota, código fora do endereço e das URLs, recarregar, marcar, queda de sinal com reenvio, parada que a equipe marcou antes, link trocado e última parada. **Grava** um entregador, cinco entregas inventadas e duas saídas. Precisa de `API_URL`; `--shots <pasta>` guarda as telas |
| `product-import.mjs` | `node scripts/live-smoke/product-import.mjs --out <arquivo>` | a importação de produtos do Eyemobile, com o dono e o gerente, em 375 px (Stage 10.3): sem as chaves, prévia que não grava, nome e grupo conferidos, produto ligado sem mudar o resto, código usado por outra pessoa no meio e segunda leitura. **Grava** as chaves e os produtos: precisa de um restaurante sem chaves e do backend apontado para o Eyemobile falso (cabeçalho do arquivo) |
| `depletion-and-replenishment.mjs` | `node scripts/live-smoke/depletion-and-replenishment.mjs` | a baixa do dia e a reposição em 375 px (Stage 9.4): dia não importado, prévia, código sem produto até o cadastro e a ficha e a volta, refazer sem somar, insumo contado, a venda no histórico, ponto de reposição, lista e aviso por e-mail. **Grava** no restaurante da conta e **substitui a venda de hoje** da primeira unidade: use um de teste. Precisa de `API_URL`; `SHOTS=<pasta>` guarda as telas |
| `delivery.mjs` | `node scripts/live-smoke/delivery.mjs --out <arquivo>` | entregadores, entregas e saídas com o dono e o gerente ao mesmo tempo, cada um no seu navegador (Stage 12.1): módulo desligado e ligado, cadastro e correção no celular de 375 px, montar a saída, reordenar por teclado e por toque, versão velha na mesma saída, link do entregador (gerar, trocar, marcar por ele), desfechos, segunda tentativa, queda de rede. **Grava**: desliga e liga "Delivery", deixa um entregador desativado e três entregas encerradas. Precisa de `API_URL`; `--shots <pasta>` guarda as telas |
| `table-page.mjs` | `node scripts/live-smoke/table-page.mjs --out <arquivo>` | a página do cliente na mesa num celular de 375 px e num tablet, e o cardápio que a equipe edita (Stage 11.2): módulo desligado, mesa fechada, pedido, resposta perdida com reenvio, preço que muda antes do envio, esgotado, conta encerrada e código trocado; confere que o código não aparece em URL nenhuma. **Grava** um produto, uma mesa (desativada no fim) e pedidos cancelados; liga "Pedidos em mesa" e o devolve como estava. Precisa de `API_URL`; `--shots <pasta>` guarda as telas |
| `safe-resend.mjs` | `node scripts/live-smoke/safe-resend.mjs --out <arquivo>` | o envio repetido em 375 px (issue #438): a resposta da entrada, da perda e do pedido da equipe se perde depois de gravada, e repetir não lança em dobro; motivo da nota recusada, cadastro oferecido no login e limite de tentativas. **Grava** um insumo com lançamentos, um produto, uma mesa (desativada no fim) e um pedido cancelado; liga "Pedidos em mesa" e o devolve como estava; no fim, tranca o login deste endereço por até um minuto. Precisa de `API_URL`; `--shots <pasta>` guarda as telas |
| `till-orders.mjs` | `node scripts/live-smoke/till-orders.mjs --out <arquivo>` | os pedidos que esperam o caixa (issue #444), com a funcionária em 375 px e o dono em 1280 px: unidade que não envia, pedido sem código, o que foi pela metade, parar o envio para digitar, cancelado depois de enviado e a volta do foco ao fechar a confirmação. **Grava** as chaves do Eyemobile, dois produtos, uma mesa (desativada no fim) e pedidos; liga "Pedidos em mesa". Precisa do Eyemobile falso com `/orders`, de `TILL_SEND_COMMAND` e de uma unidade sem pedido pendente para o caixa |
| `previous-days-deliveries.mjs` | `node scripts/live-smoke/previous-days-deliveries.mjs --out <arquivo>` | entregas e saídas de dias anteriores (issue #426), com o gerente em 375 px e o dono em 1280 px: aviso e dia de cada uma, a pendente de anteontem numa saída de hoje, a saída antiga encerrada e o dia passado. **Grava** um entregador (desativado no fim), quatro entregas e duas saídas, encerradas no fim, e **recua a data delas direto no banco**: precisa de `PSQL_COMMAND` e de um banco local |
| `not-stock-item.mjs` | `node scripts/live-smoke/not-stock-item.mjs --out <arquivo>` | o item da nota que não é estoque (issue #445), com o gerente em 375 px: marcar, desfazer, lançar com um item de fora, a nota seguinte do mesmo fornecedor e o estorno. **Grava** um insumo e duas notas fictícias, estornadas no fim |
| `names-on-screens.mjs` | `node scripts/live-smoke/names-on-screens.mjs --out <arquivo>` | o nome da pessoa e quem lançou (issues #437, #450 e #456), com o dono, o gerente e a funcionária: o dono escreve o nome em Minha conta e ele aparece, inteiro, no estoque, na nota, na baixa do dia, no pedido e na lista de usuários; em 1280 px, os botões e os limites da escala à vista. **Grava** e **substitui a venda de hoje** da unidade do gerente; devolve o nome e o módulo no fim |
| `accounts-and-units.mjs` | `node scripts/live-smoke/accounts-and-units.mjs --out <arquivo>` | correção do e-mail do dono, novo link em mãos e nome da unidade (issue #451), com a administração, o dono e o RH, em 375 e 1280 px: o endereço errado sai, o primeiro link para de valer, o segundo define a senha. **Grava** um dono pendente e uma conta de gerente (desativada no fim); o nome da unidade volta ao que era |
| `me-units.mjs` | `node scripts/live-smoke/me-units.mjs` | unidades da sessão pelo `GET /me` (Stage 2.1; variáveis no cabeçalho do arquivo) |

Os cinco da issue #462 (`till-orders`, `previous-days-deliveries`, `not-stock-item`, `names-on-screens` e
`accounts-and-units`) usam `harness.mjs`, que não é um roteiro: variáveis, saída e a pessoa logada pela tela.
Preparam pela API (`API_URL`) e aceitam `--shots <pasta>` para guardar as telas.

O esperado de cada papel em `roles.mjs` sai do mapa papel → permissões do backend
(`backend/src/restaurant_hub/features/identity/domain/value_objects/role.py`), copiado em
`PERMISSIONS` no topo do roteiro. Mudou o mapa, mude a cópia.

## Pré-requisitos

1. **Backend** (em `backend/`): `.env` copiado de `.env.example` com
   `APP_BASE_URL=http://localhost:5173` (o link de convite que o backend imprime no console passa a
   abrir a SPA), Postgres no ar (`docker compose up -d postgres`), `make migrate` e `make run`
   (API em `http://localhost:8000`).
2. **SPA** (em `frontend/`): `VITE_USE_MOCK=false npm run dev` (PowerShell:
   `$env:VITE_USE_MOCK = 'false'; npm run dev`). A SPA chama a API de `VITE_API_BASE_URL`
   (default `http://localhost:8000`).
3. **Chrome** instalado. O roteiro usa o `puppeteer-core` (devDependency, sem navegador embutido) e
   procura o Chrome em `CHROME_PATH` ou nos caminhos usuais do Windows, macOS e Linux.

## Contas

Todas com a **mesma senha** (`LIVE_PASSWORD`). Nenhuma credencial fica no repositório.

1. **Admin da plataforma.** Não há rota nem comando que o crie: é a raiz de confiança, semeada fora
   da API (ADR 2.4.0003 e 0.0.0020 do backend). Em `backend/`, com a senha na variável:

   ```bash
   export LIVE_PASSWORD='…'   # PowerShell: $env:LIVE_PASSWORD = '…'
   HASH=$(uv run python -c "import os; from argon2 import PasswordHasher; print(PasswordHasher().hash(os.environ['LIVE_PASSWORD']))")
   docker compose exec -T postgres psql -U user -d restaurant_hub -c \
     "INSERT INTO users (id, email, role, tenant_id, password_hash) VALUES (gen_random_uuid()::text, 'admin@exemplo.dev', 'platform_admin', NULL, '$HASH')"
   ```

   O hash é argon2id com os parâmetros default da `argon2-cffi`, os mesmos do backend (ADR
   2.4.0004). Usuário e banco do `psql` são os do `docker-compose.yml` (`POSTGRES_USER`,
   `POSTGRES_DB`); ajuste se o seu `.env` os mudar.
2. **Dono.** Entre na SPA como admin, Restaurantes → provisionar restaurante com o dono. O backend
   imprime no console o link de definir senha; abra-o e defina `LIVE_PASSWORD`.
3. **Gerente e RH.** Como dono, crie uma segunda unidade (Configurações → Restaurante e unidades) e
   os dois usuários (Configurações → Usuários e acessos), cada um numa unidade; defina a senha pelo
   link impresso no console.
4. **Funcionária.** Como dono ou gerente, cadastre um funcionário (Equipe → Novo funcionário) e crie
   o login dele na aba Login; defina a senha pelo link.

O roteiro lê do servidor os módulos ligados no restaurante e espera no menu só os deles: com Estoque
desligado, Estoque tem de sumir; Produtos some quando Pedidos em mesa também está desligado, e a tela explica por quê. Sem insumo cadastrado, o histórico e a
contagem saem como `PULADO`. Sem escala criada na semana corrente, a verificação do auto-preenchimento sai como
`PULADO`; o mesmo vale para "Desativar" quando não há outra conta ao alcance do papel.

## Variáveis

| Variável | Obrigatória | Para quê |
|---|---|---|
| `LIVE_PASSWORD` | sim | senha comum das contas |
| `LIVE_ADMIN`, `LIVE_OWNER`, `LIVE_MANAGER`, `LIVE_HR`, `LIVE_EMPLOYEE` | não | e-mail de cada papel; o papel sem conta sai como `PULADO` |
| `SPA_URL` | não | default `http://localhost:5173` |
| `API_URL` | não | só os roteiros que preparam pela API (`table-orders.mjs`, `courier-run.mjs`, `product-import.mjs`, `depletion-and-replenishment.mjs`, `delivery.mjs`, `table-page.mjs`, `safe-resend.mjs`); default `http://localhost:8000` |
| `POS_ACCESS_KEY`, `POS_SECRET_KEY` | só no `product-import.mjs` | as chaves que o Eyemobile falso aceita |
| `POS_ACCESS_KEY`, `POS_SECRET_KEY`, `TILL_SEND_COMMAND` | só no `till-orders.mjs` | as chaves do Eyemobile falso e o comando do backend que envia os pedidos ao caixa; no Windows roda no `cmd`, com `\` nos caminhos |
| `PSQL_COMMAND` | só no `previous-days-deliveries.mjs` | o `psql` do banco local, que recebe o SQL pela entrada |
| `CHROME_PATH` | não | caminho do Chrome, se não estiver no lugar usual |
| `LIVE_TIMEOUT_MS` | não | espera máxima por tela, default `15000` |

## Rodar

```bash
LIVE_PASSWORD=… LIVE_ADMIN=admin@… LIVE_OWNER=dono@… LIVE_MANAGER=gerente@… LIVE_HR=rh@… LIVE_EMPLOYEE=func@… \
  npm run smoke:live -- --out docs/stages/<stage>/live-smoke-roles.log
```

Sai com `0` se nada falhou, `1` se alguma verificação falhou e `2` em erro de ambiente (sem senha,
sem Chrome, SPA fora do ar). O roteiro recusa a SPA em modo demonstração; `--demo` inverte a
exigência e roda contra as contas da tela de login (senha `demo1234`), útil só para testar o
próprio roteiro — não vale como validação live.

A seção "configuração da escala" confere a rota real da Stage 4.8 (`GET /scheduling-settings`, lida
por todo papel do restaurante desde a issue #319 do backend): o dono a abre editável; gerente, RH e
funcionária a abrem pela URL em somente leitura, sem o botão de salvar. Se a tela ainda disser
"Recurso em desenvolvimento" ou "Acesso negado", a verificação falha.
