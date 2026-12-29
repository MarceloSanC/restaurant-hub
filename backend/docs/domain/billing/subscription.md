---
title: Domínio billing/subscription — plano, assinatura e pagamento (teoria canônica)
description: Camada teórica do subdomínio subscription do BC billing — plano, teste, estados por data, período, pagamento sem efeito duplicado, provedor de cobrança, acesso e o que só a conta real prova
when-use: Consultar antes de escrever qualquer Stage do Step 13 que leia, cobre, suspenda ou cancele a assinatura de um restaurante
keywords: [domain, billing, subscription, assinatura, plano, teste, atraso, suspensa, cancelada, periodo, pagamento, idempotencia, cartao, pix, boleto, asaas, aviso-de-pagamento, webhook, cadastro, termos, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: billing
subdomain: subscription
references:
  - ../../adr/13_1_0001-subscription-status-is-computed-from-stored-dates.md
  - ../../adr/13_1_0002-a-payment-is-identified-by-the-period-it-pays.md
  - ../../adr/13_2_0001-billing-http-access-and-restaurant-directory.md
  - ../../adr/13_3_0001-one-charge-per-period-issued-on-request.md
  - ../../adr/13_3_0002-payment-notice-is-a-hint-checked-with-the-provider.md
  - ../../adr/13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md
  - ../../adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md
  - ../../adr/13_5_0002-public-signup-hides-accounts-and-limits-attempts.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
---

# Domínio billing/subscription — plano, assinatura e pagamento

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão nos ADRs [13.1.0001](../../adr/13_1_0001-subscription-status-is-computed-from-stored-dates.md)
> (estado), [13.1.0002](../../adr/13_1_0002-a-payment-is-identified-by-the-period-it-pays.md)
> (pagamento), [13.3.0001](../../adr/13_3_0001-one-charge-per-period-issued-on-request.md) (cobrança) e
> [13.3.0002](../../adr/13_3_0002-payment-notice-is-a-hint-checked-with-the-provider.md) (aviso).

## 1. Propósito e escopo

Saber se o restaurante está em dia com a plataforma, até quando, e registrar o que ele pagou.

É a cobrança **da plataforma ao restaurante**. O que o cliente paga na mesa não é daqui. Ficam
fora também a nota fiscal de serviço e a cobrança por módulo.

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Plano** | As condições em vigor: preço mensal por unidade, dias de teste, dias de tolerância. Há um só, e ele é **configuração**. |
| **Assinatura** | A situação de um restaurante. Todo restaurante tem uma. |
| **Teste** | O tempo sem cobrança. Tem prazo para quem se cadastra sozinho; não tem para quem o admin da plataforma criou. |
| **Período** | O mês que um pagamento cobre, com o primeiro e o último dia. |
| **Dia da cobrança** | O dia do mês em que o período vira. |
| **Tolerância** | Os dias em atraso antes de a assinatura ser suspensa. |
| **Pagamento** | Um período pago: quanto entrou, em que dia, quem registrou. |
| **Pagamento por fora** | O que não passou pelo provedor, e o admin da plataforma marca. |
| **Cadastro** | O pedido de quem quer abrir um restaurante por conta própria. Até a confirmação, não é restaurante. |
| **Confirmação** | O uso do link enviado ao e-mail do dono. É ela que cria o restaurante. |
| **Aceite dos termos** | A versão dos termos de uso que o dono aceitou, e quando. |
| **Cobrança** | O pedido de pagamento de um período, feito ao provedor quando o dono quer pagar. |
| **Página de pagamento** | A página do provedor em que se paga a cobrança; o cartão é digitado lá. |
| **Aviso** | A mensagem do provedor de que uma cobrança mudou. |

## 3. Estados

| Estado | Quando |
|---|---|
| Em teste (`trial`) | nada foi pago e o teste não venceu, ou não tem prazo |
| Ativa (`active`) | hoje está dentro do que foi pago |
| Em atraso (`overdue`) | o que foi pago, ou o teste, acabou há no máximo a tolerância |
| Suspensa (`suspended`) | a tolerância acabou |
| Cancelada (`cancelled`) | chegou o dia do cancelamento |

1. **O estado se calcula, não se grava.** Ele sai das datas e do dia de hoje. Vencer, atrasar e
   suspender acontecem sozinhos.
2. **Sem nada gravado, o restaurante está em teste sem prazo.** Vale para os que já existiam e para
   os que o admin criar: quem os criou combinou as condições por fora.
3. **Estado não é permissão.** O que o restaurante em atraso ou suspenso pode fazer está no §7.
4. **O dia é o de Brasília**, para todos: quem cobra é a plataforma.

## 4. Período e pagamento

1. **Um período se paga uma vez.** Marcar de novo o mesmo recebimento devolve o que já existe.
   Marcar o mesmo período com outro valor ou outra data é recusado, para não esconder um engano.
2. **Só se paga o próximo período.** Pagar adiantado é pagar um de cada vez.
3. **Pagar em atraso não desloca o vencimento**: o período continua do dia seguinte ao último
   coberto.
4. **Depois de suspensa, recomeça no dia do registro.** O tempo suspenso não é cobrado, e o dia da
   cobrança passa a ser esse.
5. **Quem paga durante o teste não perde o resto dele**: o período pago começa quando o teste acaba.
6. **Mês sem o dia da cobrança usa o último dia**, e o mês seguinte volta ao dia certo.
7. **O valor recebido não é comparado ao preço do plano**: o acordo é do dono da plataforma.
8. **Cancelar vale do fim do que já está coberto**, e pagar desfaz o cancelamento.

## 5. Provedor de cobrança

O provedor é o Asaas. Ele cobra por cartão, Pix e boleto, e o restaurante paga na **página dele**.
Sem a credencial configurada não há provedor, e o admin da plataforma marca o pagamento.

1. **Nenhum dado de cartão entra aqui**, nem número, nem token. Nome, documento e e-mail de quem paga
   vão ao provedor e também não ficam gravados.
2. **Uma cobrança por período, quando o dono pede.** Ele escolhe o meio e recebe a página. Não há
   renovação automática: a documentação não diz se o cartão digitado na página vale para o mês
   seguinte (§7, P1).
3. **Uma cobrança pendente por restaurante.** Pedir de novo devolve a mesma. Mudar o meio, quem paga
   ou o valor cancela a anterior e cria outra.
4. **Pago é o pagamento confirmado**, não o dinheiro disponível: no cartão de crédito a diferença
   passa de 30 dias, e o restaurante não espera por ela.
5. **O dinheiro paga o próximo período de quando é confirmado.** Se o admin já marcou o mês por fora,
   ele paga o seguinte. O valor é o da assinatura na hora do pedido.
6. **O aviso não é acreditado.** Ele só diz qual cobrança olhar, e o estado vem do provedor. O
   restaurante vem da cobrança que gravamos. Aviso repetido, fora de ordem, forjado ou de cobrança
   que não pedimos não muda assinatura nenhuma.
7. **Aviso perdido se recupera**: quando o dono volta à cobrança, a que já foi paga é registrada.
8. **Estorno e contestação não desfazem o período.** Ficam no log, e quem decide é o dono da
   plataforma.

## 6. Acesso

Decidido no [ADR 13.2.0001](../../adr/13_2_0001-billing-http-access-and-restaurant-directory.md).

- O **dono** vê a assinatura do restaurante dele e pede a cobrança. Gerente, RH e funcionário não.
- O **admin da plataforma** vê todas e marca pagamento. Quando entra como dono de um restaurante,
  é dono: vê aquela assinatura, pode pedir a cobrança dela e não marca pagamento.

## 7. O que só a conta real prova

O adapter foi escrito pela documentação pública do Asaas, lida em 2026-12-28, e testado contra um
servidor falso. Nenhuma chamada foi feita a eles. As suposições P2 a P4 estão num módulo só
(`adapters/out/asaas/assumptions.py`).

| # | O que se supõe | Como conferir | Se for diferente |
|---|---|---|---|
| P1 | O cartão digitado na página não vale para o mês seguinte | assinatura de teste com `CREDIT_CARD`, paga na `invoiceUrl`, e a cobrança seguinte | a renovação automática passa a ser possível; é mudança do ADR 13.3.0001 |
| P2 | `CONFIRMED`, `RECEIVED`, `RECEIVED_IN_CASH` e `DUNNING_RECEIVED` são pagamento, e nenhum outro status é | pagar por cartão, Pix e boleto e ler a cobrança a cada aviso | muda a tabela de status |
| P3 | O dia do pagamento está em `clientPaymentDate`, depois em `confirmedDate`, depois em `paymentDate` | as mesmas cobranças pagas | muda a ordem dos campos |
| P4 | A `invoiceUrl` é `https` e do domínio `asaas.com`, também no ambiente de testes | criar uma cobrança em cada ambiente | muda o domínio aceito; até lá o pedido responde 503 |
| P5 | Vencimento amanhã é aceito nos três meios, e a cobrança vencida pode ser excluída | criar e cancelar | muda o vencimento mínimo |
| P6 | O boleto pago no banco depois de excluído aqui ainda gera aviso e se lê pela API | pagar um boleto de teste já excluído | esse dinheiro só aparece no painel deles |
| P7 | A listagem por `externalReference` acha a cobrança logo depois de criada | criar e listar em seguida | a retomada de resposta perdida precisa esperar |
| P8 | O CNPJ com letras é aceito | cadastrar um | recusar aqui, com mensagem própria |
| P9 | A conta tem os três meios habilitados, e o preço passa do valor mínimo de cada um | criar uma cobrança de cada | oferecer só os habilitados |
| P10 | O aviso é respondido em menos de 10 segundos, com a conferência no meio | medir na conta de testes | guardar o aviso e processar depois |

**Ao configurar a conta**: sortear o token do aviso; assinar os eventos de cobrança, pelo menos
`PAYMENT_CONFIRMED`, `PAYMENT_RECEIVED`, `PAYMENT_REFUNDED` e `PAYMENT_CHARGEBACK_REQUESTED`; e decidir
quais mensagens o Asaas manda ao pagador, porque o e-mail dele vai no cadastro.

## 8. Cadastro público

Decidido nos ADRs
[13.5.0001](../../adr/13_5_0001-self-signup-is-a-pending-record-until-the-email-is-confirmed.md) e
[13.5.0002](../../adr/13_5_0002-public-signup-hides-accounts-and-limits-attempts.md).

1. **O cadastro só vira restaurante quando o dono confirma o e-mail.** Restaurante, dono e teste
   nascem na confirmação. Cadastro abandonado é apagado depois que o link vence.
2. **O teste conta do dia da confirmação**, não do pedido.
3. **O dono define a senha pelo caminho do convite**: a confirmação entrega o link da senha.
4. **A resposta é a mesma haja conta com o e-mail ou não.** Quem já tem conta recebe um aviso no
   e-mail; quem fez o pedido não fica sabendo.
5. **Há limite de pedidos por hora**, por endereço de rede e por e-mail.
6. **O aceite guarda a versão e o instante**, com o nome e o e-mail de quem aceitou. O texto dos
   termos não mora aqui. Aceitar uma versão que não é a atual é recusado.
7. **Nasce desligado.** Quem liga é a configuração do servidor.

## 9. O que o restaurante em atraso pode fazer

Decidido no [ADR 13.4.0001](../../adr/13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md).
Só vale com o bloqueio ligado na configuração do servidor; desligado, nenhum estado tem efeito.

1. **Em teste, ativa e em atraso: tudo.** Em atraso, o dono vê o dia em que passa a só consulta.
2. **Suspensa ou cancelada: só consulta.** Toda gravação é recusada, para todo papel, com um motivo
   que a tela sabe explicar. Continuam abertos entrar, sair, trocar a senha, ver a assinatura e pagar.
3. **Pagou, volta na hora**, sem entrar de novo.
4. **O admin da plataforma não é afetado.** Quando age como dono, segue a regra do restaurante.
5. **Sem login também não se grava num restaurante suspenso** (o pedido pelo código da mesa). O
   cliente não fica sabendo da assinatura. O aviso de pagamento do provedor é sempre aceito.
6. **Se a assinatura não puder ser lida, a gravação passa** e o defeito vai para o log: um problema
   nosso não para quem está em dia.
