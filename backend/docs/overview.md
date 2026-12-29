---
title: Visão Geral — restaurant-hub
description: Business briefing da plataforma SaaS modular de gestão de restaurantes (escala, estoque, pedidos, delivery + hub de análise)
when-use: Consultar no início de qualquer nova sessão de detalhamento ou planejamento; serve como contexto base do projeto inteiro
keywords: [overview, briefing, restaurantes, escala, saas, hub, multi-tenant]
status: done
created_at: 2026-07-10
updated_at: 2026-12-28
project_name: restaurant-hub
stakeholders:
  - Sponsor / Desenvolvedor / Admin da plataforma: Marcelo (Whaka)
  - Dono do restaurante piloto: a definir (feedback de produto)
---

# Visão Geral — restaurant-hub

> Documento vivo, mas mudanças estruturais (escopo, objetivos) exigem revisão consciente. Atualizações tópicas (stakeholders, contexto) podem ser feitas inline.

## 1. Resumo executivo

**restaurant-hub** (nome de trabalho; sigla/marca definitiva será escolhida depois) é um SaaS web modular de gestão de restaurantes. Cada setor da operação vira um módulo entregue incrementalmente — começando pela escala de funcionários, seguido de estoque de insumos, pedidos em mesa e delivery — e todos alimentam um **hub** de dashboards onde diretores analisam dados para insight e tomada de decisão. Nasce operando um restaurante piloto, mas é modelada desde o primeiro dia para múltiplos restaurantes (tenants), cada um com múltiplas unidades.

## 2. Contexto de negócio

### Problema
A escala é feita em planilha e papel: o gerente precisa lembrar manualmente das últimas escalas, realocar pessoas em urgências e acionar extras (ou o próprio dono/chef) para cobrir picos e buracos. O estoque não avisa quando um insumo está acabando. Os diretores decidem sem dados consolidados da operação.

### Oportunidade
Centralizar a operação em módulos integrados: escala montada automaticamente e com justiça distributiva, previsto × realizado do ponto sem conferência manual, estoque com alerta de reposição, e um hub que transforma dados operacionais em insight de direção. Como SaaS, o mesmo produto pode ser vendido a outros restaurantes no futuro.

### Estado atual
Escala em planilha/papel. O piloto já opera com **Control ID** (ponto por reconhecimento facial; acesso presumido via nuvem) e PDV **Getnet Eyemobile** — as integrações serão contra sistemas reais em produção, não hipotéticos.

## 3. Escopo

### Dentro do escopo — primeira entrega (fundação + módulo escala)
- Fundação SaaS multi-tenant: restaurante (tenant) → unidades → funcionários por unidade. Unidades não compartilham funcionários (não se enxergam), mas o cadastro pode ser **copiado** para outra unidade.
- RBAC: papéis dono, gerente, RH e funcionário + **admin de plataforma** (gerencia acessos/tenants); permissões definem quem faz o quê; trilha de auditoria das alterações.
- Funcionário cadastrado pelo gerente; **login opcional** ("criar login para este funcionário") via convite por e-mail ou senha provisória entregue em mãos; perfil de jornada **fixa** (carga horária determinada) ou **sob demanda** (extra/gerente/dono), com preferência de turno; períodos de **indisponibilidade** na página do funcionário (cobre férias/atestados na v1).
  > **Nota (2026-09-26, Stage 3.5):** a "senha provisória entregue em mãos" foi implementada como o **mesmo link de definição de senha do convite, entregue em mãos** (impresso/QR/mensagem), com prazo próprio — o gestor nunca conhece a senha da pessoa ([ADR 3.5.0002](./adr/3_5_0002-pending-account-and-setup-link-as-in-hand-credential.md); regras em [`workforce.md` §3.8](./domain/staff/workforce.md)).
- Escala com período configurável (default **semanal**): por dia, habilitam-se faixas de horário livres e define-se a **demanda por função × faixa** (ex.: qua = 1 cozinheiro 16h–00h + 1 assistente 18h–23h + 2 atendentes 16h–00h). Funções são criadas e parametrizadas pelo gerente — nada é pré-determinado.
  > **Nota (2026-11-16, Stage 3.11):** a função continua **do restaurante** ("customizável por restaurante", §9) e passou a ter **habilitação por unidade** — vale em todas as unidades ou num conjunto delas. Cada unidade lista só as funções habilitadas nela; o gerente cria e habilita função nas unidades que enxerga, e "todas as unidades" exige alcance sobre o restaurante inteiro. É refinamento, não reversão: o dono da função não mudou ([ADR 3.11.0001](./adr/3_11_0001-job-function-unit-enablement-model.md); regras em [`workforce.md` §3.2](./domain/staff/workforce.md)).
- **Auto-preenchimento**: respeita carga, preferência de turno e indisponibilidade; prioriza jornada fixa e usa sob demanda como transbordo quando os fixos estouram; busca **justiça distributiva** com base no histórico (rodízio de fins de semana/turnos ruins). Sem otimização de custo na v1.
- **Validações parametrizáveis por restaurante** (modo bloquear ou avisar): sobreposição de alocação, descanso entre jornadas, tetos de horas etc. Avisos ao vivo durante a edição; o editor corrige ou aceita conscientemente.
- Publicação: **salvar = publicar**; e-mail opcional a cada atualização (opção "sempre notificar alterações na escala"); **imagem/tabela gerada sob demanda** (botão gerar/imprimir) para divulgação manual; funcionário com login consulta a própria escala.
- Integração **Control ID (nuvem)**: importar marcações e exibir **previsto × realizado**; sem alertas na v1 — apenas relatório no hub.
- **Hub (aba escala)**: visão principal é o **calendário** dia/semana/mês com mini-cards de funcionários sobre as faixas de funcionamento; em seguida, métricas de cobertura da demanda, previsto × realizado, horas contratadas × escaladas × cumpridas e uso de extras. Visão por unidade + **"Unidade Geral"** (agregado/comparativo entre unidades do mesmo restaurante).
- Fácil visualização das escalas anteriores ao montar a nova.

### Dentro do escopo — módulos subsequentes (Steps futuros; ordem indicativa, pode mudar ou paralelizar)
1. **Controle de estoque de insumos**: entrada por nota fiscal; baixa por fechamento de caixa × receita/ficha técnica dos produtos; alertas de reposição.
2. **Integração PDV Getnet Eyemobile**: dados de fechamento de caixa (diário/mensal).
3. **Pedidos em mesa**: tablet na mesa ou QR code abrindo página web no celular do cliente.
4. **Delivery**: gestão de entregadores e rotas de entrega.
5. **Auto-cadastro de restaurantes** com cobrança/assinatura e onboarding guiado.

### Fora do escopo (explicitamente) — v1
- Folha de pagamento / valorização monetária de horas extras; banco de horas formal.
- Solicitação de troca de turno pelo funcionário (gerente com permissão edita direto).
- App nativo (web responsivo atende funcionário no celular).
- Auto-cadastro e cobrança (Step futuro).
- Tutorial/onboarding guiado (futuro).
- Alertas de ponto em tempo real (v1 = só relatório).
- Otimização de custo no auto-preenchimento.
- i18n (PT-BR na v1; tradução vira etapa futura se necessário).

### Premissas
- **ASSUM-1**: o Control ID do piloto é acessível por API na nuvem (Control iD Cloud / RHiD) no plano contratado. Validar antes da stage de integração.
  > **Nota (2026-12-28, Stage 7.1):** confirmado em parte, só pela documentação pública. A API de nuvem do RHiD existe e entrega as marcações no formato oficial (AFD); o iDCloud é o transporte entre o relógio e o RHiD, não uma API de marcações para nós. Falta confirmar com o piloto a assinatura e o acesso ([`attendance.md` §8](./domain/timeclock/attendance.md); [ADR 7.1.0001](./adr/7_1_0001-time-records-come-from-the-afd-through-a-vendor-neutral-port.md)).
- **ASSUM-2**: o Eyemobile expõe API/exportação dos dados de fechamento de caixa. Validar antes do módulo de estoque.
  > **Nota (2026-12-28, issue #330):** confirmada na documentação, falta confirmar na conta do piloto. A API pública (v1.10.0) lista vendas com itens, quantidades, pagamentos e cancelamentos, turnos de caixa, produtos e pedidos, e aceita pedido novo. As chaves saem pelo suporte do Eyemobile, e a tabela de planos marca "API pública e customizações" só no Premium e no Enterprise. Não há documentação pública da exportação em planilha. A validação com a conta real é a Stage 10.6.
- **ASSUM-3**: free tier de e-mail transacional (Resend 3k/mês, Brevo 300/dia ou SendGrid 100/dia) cobre o volume de notificações do piloto.
- **ASSUM-4**: o piloto opera 1 unidade hoje (multi-unidade modelado desde já, exercitado quando existir a 2ª).
- **ASSUM-5**: quadro do piloto em porte pequeno/médio (dezenas de funcionários, não centenas).

### Decisões de kickoff (2026-07)
Decisões do sponsor registradas no kickoff do loop autônomo de Stages 1.2 → 3.5, em três rodadas. Esta lista é a **numeração canônica**: toda citação "kickoff #N" no repositório aponta para o item N daqui. As decisões foram incorporadas aos concepts e ADRs das Stages que as consumiram.

*Rodada 1 — 2026-07-16:*
1. **Usuário ↔ unidade:** papel **único** no tenant + tabela de vínculo usuário↔unidade para visibilidade; dono e admin de plataforma enxergam todo o tenant e ignoram o vínculo. Papel por unidade evolui depois como coluna no vínculo.
2. **E-mail de login:** único **global**; a conta pertence a um tenant; login sem seletor de tenant.
3. **Admin de plataforma:** vive **fora de qualquer tenant** — exceção explícita às invariantes de isolamento.
4. **Refresh token:** **persistido e rotacionado** (revogável), com tabela de sessões; logout e desligamento cortam o acesso.
5. **Jornada fixa:** carga = **horas por semana** + preferência de turno.
6. **Preferência de turno:** **períodos nomeados do dia** (manhã, tarde, noite, madrugada).
7. **E-mail real:** provedor **Resend**; ConsoleSender em dev.
8. **Cadência do loop** (processo, não produto): merge automático por Stage após auditoria verde; pausa humana no fim de cada Step.

*Rodada 2 — 2026-07-19:*
9. **Gerente** vê **apenas as unidades atribuídas** a ele — sem bypass de escopo; só dono e admin de plataforma fazem bypass.
10. **Mantidos os 5 papéis** no modelo; ouro/prata/bronze é linguagem de produto; RH é variante de gerente (prata).
11. **Valor monetário por período extra** fica **fora da v1**: o período extra é uma classificação ("conta ou não para a carga"), sem dinheiro.

*Rodada 3 — 2026-07-19 (Stage 2.4):*
12. Só o **admin de plataforma** cria **restaurante**; o dono cria e gerencia **unidades**. *Desde a Stage 13.5, o cadastro público também cria restaurante quando está ligado; nasce desligado ([ADR 13.5.0001](./adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md)).*
13. **Janela de revogação** fechada por **TTL curto do access token** (15 min), sem introspecção por request; o TTL é configuração. Logout e desligamento cortam o refresh na hora e o access em até 15 min.

> **Numeração legada (issue #129).** Artefatos das Stages 2.1 e 2.2 citaram "kickoff #N" pela **posição** na lista "Decisões já fechadas" da issue da Stage, não por esta numeração. O 4º item da issue #17 ("papéis RBAC fixos", o RBAC desta §3, ratificado depois pela decisão 10) aparece como "kickoff #4" no concept 2.1 §3 e §7. O 1º item da issue #20 (sessão revogável — decisão **4**) aparece como "kickoff #1" no [ADR 2.2.0001](./adr/2_2_0001-revocable-refresh-session-port.md) e no concept 2.2 §1, §4 e §7.1. O 4º item da issue #20 ("dois eixos de acesso", modelagem da Stage 2.1 no [ADR 2.1.0001](./adr/2_1_0001-identity-aggregates-and-membership.md), derivada da decisão 1) aparece como "kickoff #4" no [ADR 2.2.0002](./adr/2_2_0002-authorization-two-axes-fail-closed.md) e no concept 2.2 §7.2. Os ADRs têm errata; os concepts `done` ficam como estão e se leem por este mapa.

## 4. Objetivos

### Objetivos gerais
- Substituir planilha/papel na gestão de escala do restaurante piloto.
- Dar aos diretores visão de dados por setor (hub) para decisão inteligente.
- Construir plataforma modular e escalável que absorva novos módulos, novos restaurantes e particularidades por configuração/estratégias plugáveis — sem retrabalho estrutural e sem overengineering descalibrado.

### Critérios de sucesso
- **Feedback dos usuários do piloto** é a fonte primária de avaliação (decisão do sponsor).
- Escala da semana montada no sistema em minutos (auto-preenchimento + ajustes); planilha/papel abandonados após algumas semanas de adoção.
- Divergências previsto × realizado visíveis no hub sem conferência manual.
- Diretores consultando o hub semanalmente.

## 5. Stakeholders

| Papel | Nome / Área | Interesse principal |
|---|---|---|
| Sponsor / Desenvolvedor / Admin da plataforma | Marcelo (Whaka) | Plataforma modular, escalável e vendável a múltiplos restaurantes |
| Dono do restaurante piloto | a definir | Escala sem esforço manual; visão da operação; dá feedback de produto |
| Gerente / RH (usuários primários) | restaurante piloto | Montar/ajustar escala rápido, com validações, histórico e auditoria. *(Nota 2026-09-13: RH **consulta** a escala — leitura nas unidades de que é membro; montar/ajustar é do gerente e do dono — [ADR 3.4.0006](adr/3_4_0006-staff-rbac-two-permissions-and-hr-parity.md) + [ADR 4.1.0004](adr/4_1_0004-hr-reads-schedules-in-member-units.md).)* |
| Funcionários | restaurante piloto | Consultar a própria escala (login ou imagem divulgada) |

## 6. Restrições

### Técnicas
- **Backend**: Python 3.12, FastAPI 0.111+, PostgreSQL 15+, SQLAlchemy 2 (Core), Alembic, Pydantic v2, uv, Docker — arquitetura hexagonal + vertical slices (boilerplate do `whaka-dev-project-template`).
- **Frontend**: repositório separado seguindo os padrões do `erp-intel-frontend` — React 19, TypeScript 5.9, Vite 8, Tailwind CSS 4, TanStack Query 5, React Router 7, Radix UI, Recharts, Vitest; tipos gerados do OpenAPI do backend (`openapi-typescript`, contract-first).
- **Dois repositórios** (back e front), cada um com o pipeline de docs do padrão Whaka. Git somente nos repos do sistema — o template permanece sem git (decisão do sponsor; gates de doc na Fase 1–2 são flip de status sem commit, e o histórico começa no bootstrap).
- **Hospedagem: indefinida** — estudo de custo comparará nuvem × executável instalado na máquina do restaurante. Docker desde o dia 1 mantém as duas portas abertas.
- Fuso horário configurável por unidade.

### Negócio
- Desenvolvimento **solo** (Marcelo); dono do piloto participa com feedback.
- **Qualidade > prazo**: sem deadline; cada feature nasce com a mínima abordagem que a torna viável, sem restringir evolução futura para ferramenta mais robusta.
- Custo de infraestrutura minimizado (motivação do estudo de hospedagem).

### Regulatórias / compliance
- **LGPD** básica (dados pessoais de funcionários: jornada, ponto, e-mail); aprofundar apenas se alguma feature exigir legalmente.
- Regras trabalhistas (CLT) **não são hard-coded**: entram como validações configuráveis por restaurante (ex.: descanso entre jornadas; antecedência de convocação de intermitente, se o restaurante adotar esse contrato).

## 7. Abordagem geral

Monolito modular Python em arquitetura hexagonal com vertical slices por bounded context (um módulo de negócio por entrega), com frontend SPA em repositório separado consumindo a API via contrato OpenAPI. Particularidades de cada restaurante são absorvidas por **configuração** e por **estratégias plugáveis** (políticas intercambiáveis por tenant) — nunca por hard-code. O hub é consumidor dos dados que cada módulo produz: cada novo módulo nasce com sua aba/painéis. Entrega incremental: fundação + módulo escala primeiro (valor imediato ao piloto); módulos seguintes em Steps próprios do roadmap. A decisão de hospedagem fica para um estudo de custo dedicado (nuvem × instalação local), com a tensão registrada entre instalação local por restaurante e o futuro auto-cadastro SaaS central.

## 8. Riscos conhecidos

| Risco | Impacto | Mitigação inicial |
|---|---|---|
| API do Control iD (nuvem) com acesso/documentação aquém do esperado no plano contratado | alto | Validar ASSUM-1 com spike antes da stage de integração; port de ponto independente de fornecedor |
| Tensão hospedagem nuvem × instalação local adiada | médio | Docker + 12-factor desde o início; estudo de custo como stage própria antes do deploy do piloto |
| Escopo dos módulos futuros crescer antes de a escala fechar | médio | Pipeline de Steps/Stages com gates; um módulo por entrega |
| Dependência de desenvolvedor único | médio | Pipeline de docs/ADRs/gates preserva contexto e permite retomada em qualquer sessão |

## 9. Glossário

Termos escolhidos por pesquisa de mercado (jul/2026) priorizando o vocabulário real do food service brasileiro:

- **Escala**: quadro de quem trabalha em quais dias/turnos (período configurável; default semanal).
- **Turno**: faixa de horário demandada/trabalhada num dia (ex.: 16h–00h).
- **Setor**: área da operação (cozinha, salão, bar, caixa...). Preferido a "praça", jargão interno de brigada.
- **Função**: papel de trabalho customizável por restaurante (cozinheiro, atendente...); a demanda da escala é definida por função.
- **Demanda / Vaga**: necessidade de N pessoas de uma função num turno de um dia.
- **Jornada fixa / sob demanda**: perfis de carga do funcionário — carga horária determinada vs. atuação quando acionado (extra, gerente, dono). "Intermitente" designa apenas o contrato CLT específico.
- **Extra**: pessoa sob demanda acionada para cobrir turno/reforçar a equipe (freelancer de diária — termo consagrado no setor).
- **Publicar**: salvar a escala tornando-a visível (dispara notificações, se habilitadas).
- **Previsto × Realizado**: comparação da escala planejada com as marcações do Control ID.
- **Hub**: área de dashboards por setor para diretores.
- **Unidade Geral**: visão agregada/comparativa entre as unidades de um restaurante.
- **Tenant**: um restaurante cliente da plataforma, isolado dos demais.

## 10. Referências

- Pipeline/template: `whaka-dev-project-template` — `RUNBOOK-INIT-PROJECT.md` (Fases 1–2 conduzidas em sessão Claude Code, 2026-07-09/10).
- Padrões do frontend: `C:\Users\Marcelo\Documents\Code\erp-intel-frontend` (docs/ + stack de referência).
- Control iD (ponto na nuvem — Control iD Cloud / RHiD): https://www.controlid.com.br/
- Getnet Eyemobile: PDV em operação no piloto (ASSUM-2). Acessos em 28 dez. 2026:
  - EYEMOBILE. **Eyemobile API**, versão 1.10.0 (arquivo de 22 abr. 2025). https://docs.eyemobile.com.br. Autenticação: "Entre em contato com o suporte Eyemobile e solicite um usuário de API para o ambiente de testes e produção." Vendas: `GET /transactions` (filtros `start`, `end`, `point_id`, `cancelled`), com `transaction_items` (`product`, `quantity`, `total`). Turno: `shift.date`, "data em que turno foi aberto". Pedidos: `GET` e `POST /orders`, com `provider` 0 = Eyemobile e 1 = iFood. Webhook só para `transaction` e `customer`.
  - EYEMOBILE. **Planos**. https://www.eyemobile.com.br/planos/. A linha "API pública e customizações" está marcada em Premium e Enterprise; "Cardápio digital" (pedido "pelo QR Code na mesa"), em Escalar, Premium e Enterprise; "KDS e central de pedidos" e "Integração com iFood", em todos.
- Nota fiscal de compra (sustenta a entrada por XML — Stages 9.3 e 9.4). Acessos em 28 dez. 2026:
  - CONFAZ. **Ajuste SINIEF 07/05**, cláusula sétima, § 7º, I: "Deverá, obrigatoriamente, ser encaminhado ou disponibilizado download do arquivo da NF-e e seu respectivo Protocolo de Autorização de Uso: I - ao destinatário da mercadoria, pelo emitente da NF-e, imediatamente após o recebimento da autorização de uso da NF-e". https://www.confaz.fazenda.gov.br/legislacao/ajustes/2005/AJ007_05
  - PROJETO NOTA FISCAL ELETRÔNICA. **Nota Técnica 2014.002, v1.40** (NFeDistribuicaoDFe), lida em cópia de terceiro (o portal da NF-e não respondeu ao acesso automático): a busca automática exige certificado digital da empresa, os documentos ficam "por até 90 dias" e, sem manifestação do destinatário, "será retornado apenas o resumo da NF-e". https://www.reformatributaria.com/wp-content/uploads/2026/07/NT2014.002_v1.40-WsNFeDistribuicaoDFe-CNPJ-alfa.pdf
- Cobrança recorrente (sustenta as opções da Stage 13.3). Acessos em 28 dez. 2026:
  - BANCO CENTRAL DO BRASIL. **Guia de implementação do Pix Automático**, versão 1.3, §12: recebimento "exclusivamente para usuários recebedores detentores de CNPJ"; a oferta é "facultativa na ponta recebedora"; "É vedada cobrança de tarifa do usuário pagador"; e o banco do pagador pessoa jurídica pode pedir dispensa de oferecê-lo. https://www.bcb.gov.br/content/estabilidadefinanceira/pix/automatico/guia_pix_automatico.pdf
  - ASAAS. **Diferença entre Pix Automático e Assinaturas**: assinatura com "Boleto, Pix ou cartão de crédito"; débito automático só no cartão ou no Pix Automático. https://docs.asaas.com/docs/diferen%C3%A7a-entre-pix-autom%C3%A1tico-e-assinaturas-1. Há ambiente de testes "sem movimentar valores reais" (https://docs.asaas.com/docs/sandbox).
- Pesquisa de terminologia: [Factorial HR](https://factorialhr.com.br/blog/escala-restaurante/), [Shifton](https://shifton.com/features/shift-schedule/), [Goomer](https://goomer.com.br/blog/contratar-garcom-freelancer), [EPOC](https://epoc.com.br/blog/garcom-freelancer/), [GastronoMundo](https://www.gastronomundo.com/brigada-de-cozinha/), [Saipos](https://saipos.com/sistema/restaurante/brigada-de-cozinha), [tio.digital](https://blog.tio.digital/contrato-intermitente-para-bares-e-restaurantes/), [Fecomercio](https://www.fecomercio.com.br/noticia/atente-se-as-regras-de-remuneracao-e-convocacao-do-trabalhador-intermitente).
- Segurança e multi-tenancy da borda HTTP (fontes primárias — onde o identificador de tenant é endereçado, autorização no boundary; consumidas por **ADR 0.0.0005**, que as cita por inteiro com autor/título/URL e é onde se lê o argumento, não só a lista; verificadas em 2026-08-18): Hardy, *The Confused Deputy* (ACM SIGOPS OSR 22(4), 1988) · OWASP API1:2023 BOLA · OWASP ASVS 4.0.3 V4.1.1/V4.1.2 · Azure Architecture Center, *Identity in a multitenant solution* · AWS Well-Architected SaaS Lens, *Preventing cross-tenant access* · Auth0, *Work with Organization tokens*. **Registradas aqui como ponteiro, não como cópia** — a lista canônica de cada fonte vive no `## References` do ADR (o passo 1 da barra de fontes trata os dois como âncora), e duplicar URLs em dois lugares é como as duas listas divergem.
- Legislação trabalhista (fonte primária — fronteira terminológica sob demanda × intermitente; consumida por `docs/domain/staff/workforce.md`; verificada no Planalto em 2026-07-23):
  - BRASIL. **Decreto-Lei nº 5.452, de 1º de maio de 1943** (Consolidação das Leis do Trabalho), arts. 443, *caput* e § 3º, e 452-A, com redação dada pela **Lei nº 13.467, de 13 de julho de 2017** (Reforma Trabalhista). Texto consolidado. Brasília: Presidência da República. Disponível em: https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm. Acesso em: 23 jul. 2026.
  - BRASIL. **Lei nº 13.467, de 13 de julho de 2017**. Altera a Consolidação das Leis do Trabalho (CLT). Disponível em: https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2017/lei/l13467.htm. Acesso em: 23 jul. 2026.
  - (Nota: a MP nº 808/2017, que alterava temporariamente o art. 452-A e criava os arts. 452-B a 452-H, teve vigência encerrada em 23/04/2018 — Ato Declaratório CN nº 22/2018 — e não integra o direito vigente.)
- Legislação trabalhista — jornada, descansos e negociação coletiva (fonte primária — sustentam o **default e os limites** das validações configuráveis da Stage 4.2 e os conceitos da 4.1, nunca comportamento fixo — §6; consumidas por `docs/domain/scheduling/shift-scheduling.md` e pelos ADRs 4.1.0002/4.1.0003, que as citam por inteiro; verificadas no Planalto por download direto em 2026-09-13). **Registradas aqui como ponteiro, não como cópia** — a lista canônica de cada fonte vive no §7 do doc de domínio e no `## References` dos ADRs:
  - BRASIL. **Constituição da República Federativa do Brasil de 1988**, art. 7º, XIII e XV. Disponível em: https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm. Acesso em: 13 set. 2026.
  - BRASIL. **Decreto-Lei nº 5.452, de 1º de maio de 1943** (CLT), arts. 58, 58-A, 59, 59-A, 61, 66, 67, 68, 70, 71, 73, 74, 611-A e 611-B (redações vigentes conforme notas do consolidado: Lei nº 13.467/2017, Lei nº 13.874/2019, MP nº 2.164-41/2001, Decreto-Lei nº 9.666/1946, Decreto-Lei nº 229/1967; redações da MP nº 808/2017 e da MP nº 905/2019 com vigência encerrada). Disponível em: https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm. Acesso em: 13 set. 2026.
  - BRASIL. **Lei nº 605, de 5 de janeiro de 1949** (repouso semanal remunerado e feriados), art. 1º. Disponível em: https://www.planalto.gov.br/ccivil_03/leis/l0605.htm. Acesso em: 13 set. 2026.
  - BRASIL. **Lei nº 10.101, de 19 de dezembro de 2000**, art. 6º, *caput* e parágrafo único, com redação da **Lei nº 11.603, de 5 de dezembro de 2007**. Disponível em: https://www.planalto.gov.br/ccivil_03/leis/l10101.htm. Acesso em: 13 set. 2026.
  - BRASIL. **Decreto nº 10.854, de 10 de novembro de 2021**, arts. 153, 154, 158 § 4º e 187, I (revoga o Decreto nº 27.048/1949, citado só como evidência histórica). Disponível em: https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/decreto/D10854.htm. Acesso em: 13 set. 2026.
  - BRASIL. Ministério do Trabalho e Previdência. **Portaria MTP nº 671, de 8 de novembro de 2021**, Anexo IV. DOU 11/11/2021, Seção 1, p. 217 — **texto não verificado** (a URL do DOU devolve 404; compilada em gov.br restrita); não sustenta regra.
  - BRASIL. Tribunal Superior do Trabalho. **OJ nº 355 da SBDI-1**, **Súmula nº 110** e **Súmula nº 444**, textos confirmados em acórdãos do backend oficial (TST-RR-1009-03.2014.5.12.0016; TST-RR-29800-32.2009.5.17.0011) via https://jurisprudencia-backend2.tst.jus.br/rest/documentos/. Acesso em: 13 set. 2026. (A Súmula 444 é anterior à Lei nº 13.467/2017 e diverge do art. 59-A vigente — citada com essa ressalva.)
- Calendário e fuso horário (fonte primária — método; sustentam o dia de início configurável, o dia operacional e a chave IANA do fuso da unidade — ADRs 4.1.0002 e 4.1.0005; verificadas em 2026-09-13):
  - PYTHON SOFTWARE FOUNDATION. **datetime — Basic date and time types** (`date.isoweekday()`, `date.isocalendar()`). Disponível em: https://docs.python.org/3/library/datetime.html. Acesso em: 13 set. 2026.
  - PYTHON SOFTWARE FOUNDATION. **zoneinfo — IANA time zone support**. Disponível em: https://docs.python.org/3/library/zoneinfo.html. Acesso em: 13 set. 2026.
  - GANSSLE, Paul. **PEP 615 – Support for the IANA Time Zone Database in the Standard Library** (2020; Final; Python 3.9). Disponível em: https://peps.python.org/pep-0615/. Acesso em: 13 set. 2026.
  - BELOPOLSKY, Alexander; PETERS, Tim. **PEP 495 – Local Time Disambiguation** (2015; Final; Python 3.6). Disponível em: https://peps.python.org/pep-0495/. Acesso em: 13 set. 2026.
  - IANA. **Time Zone Database** (tzdata 2026d, 2026-09-11). Disponível em: https://www.iana.org/time-zones. Acesso em: 13 set. 2026.
  - BRASIL. **Decreto nº 9.772, de 25 de abril de 2019** (encerra a hora de verão no território nacional) — sustenta a premissa "America/Sao_Paulo sem DST" registrada sem fonte no ADR 3.1.0005. Disponível em: https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/decreto/D9772.htm. Acesso em: 13 set. 2026.
