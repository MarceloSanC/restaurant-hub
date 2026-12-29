---
title: Domínio billing/subscription — plano, assinatura e pagamento (teoria canônica)
description: Camada teórica do subdomínio subscription do BC billing — plano, teste, estados por data, período, pagamento sem efeito duplicado, provedor de cobrança e acesso
when-use: Consultar antes de escrever qualquer Stage do Step 13 que leia, cobre, suspenda ou cancele a assinatura de um restaurante
keywords: [domain, billing, subscription, assinatura, plano, teste, atraso, suspensa, cancelada, periodo, pagamento, idempotencia, cartao, pix, boleto, asaas, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: billing
subdomain: subscription
references:
  - ../../adr/13_1_0001-subscription-status-is-computed-from-stored-dates.md
  - ../../adr/13_1_0002-a-payment-is-identified-by-the-period-it-pays.md
  - ../../adr/13_1_0003-payment-provider-port-speaks-of-collections-and-charges.md
  - ../../adr/13_2_0001-billing-http-access-and-restaurant-directory.md
  - ../../adr/13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
---

# Domínio billing/subscription — plano, assinatura e pagamento

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão nos ADRs [13.1.0001](../../adr/13_1_0001-subscription-status-is-computed-from-stored-dates.md)
> (estado), [13.1.0002](../../adr/13_1_0002-a-payment-is-identified-by-the-period-it-pays.md)
> (pagamento) e [13.1.0003](../../adr/13_1_0003-payment-provider-port-speaks-of-collections-and-charges.md)
> (provedor).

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
| **Cobrança recorrente** | O acordo no provedor que gera uma **cobrança** por mês. |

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

O provedor cobra por cartão, Pix e boleto, e o restaurante paga na **página dele**.

1. **Nenhum dado de cartão entra aqui**, nem número, nem token.
2. **Pago é o pagamento confirmado**, não o dinheiro disponível: no cartão de crédito a diferença
   passa de 30 dias, e o restaurante não espera por ela.
3. **O mesmo pagamento chega mais de uma vez**: o provedor repete avisos, e avisa em eventos
   diferentes a confirmação e a liquidação. O que identifica o pagamento é a cobrança, não o aviso.
4. **Mudar o valor vale para a próxima cobrança**, não para a que já saiu.

## 6. Acesso

Decidido no [ADR 13.2.0001](../../adr/13_2_0001-billing-http-access-and-restaurant-directory.md).

- O **dono** vê a assinatura do restaurante dele. Gerente, RH e funcionário não.
- O **admin da plataforma** vê todas e marca pagamento. Quando entra como dono de um restaurante,
  é dono: vê aquela assinatura e não marca pagamento.

## 7. O que o restaurante em atraso pode fazer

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
