---
title: Domínio delivery/own-deliveries — entregadores e entregas próprias (teoria canônica)
description: Camada teórica do subdomínio own-deliveries do BC delivery — entregador, entrega digitada, estados, motivo da não entrega, lista do dia, acesso e prazo de guarda do dado do cliente
when-use: Consultar antes de escrever qualquer Stage do Step 12 que crie, mude ou liste entrega ou entregador, e antes de guardar, exibir ou registrar em log dado de cliente final
keywords: [domain, delivery, own-deliveries, entrega, entregador, estado, transicao, motivo, valor-a-receber, lista-do-dia, fuso, lgpd, retencao, dado-pessoal, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: delivery
subdomain: own-deliveries
references:
  - ../../adr/12_1_0001-delivery-states-move-forward-under-a-version.md
  - ../../adr/12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md
  - ../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
---

# Domínio delivery/own-deliveries — entregadores e entregas próprias

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão no [ADR 12.1.0001](../../adr/12_1_0001-delivery-states-move-forward-under-a-version.md)
> (estados e versão), no
> [ADR 12.1.0002](../../adr/12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md)
> (dado do cliente) e no
> [ADR 12.2.0001](../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md)
> (acesso e dia).

## 1. Propósito e escopo

Saber o que cada unidade tem para entregar hoje, com quem está e como terminou.

Só entram as entregas feitas por **entregador do próprio restaurante**. Pedido entregue por
aplicativo (iFood) continua no aplicativo. Ficam fora o pagamento ao entregador e o caixa.

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Entregador** | Quem leva as entregas de **uma unidade**. Tem nome e telefone, e pode estar ativo ou não. Não é, por si, um funcionário do BC `staff` nem uma conta de acesso. |
| **Entrega** | Um pedido a levar a um endereço: cliente, valor a receber, observação e estado. É da unidade. |
| **Cliente** | Quem recebe: nome, endereço e, se informado, telefone. Vive **dentro** da entrega; não há cadastro de clientes. |
| **Valor a receber** | O que o entregador cobra na porta. Zero quer dizer que já está pago. |
| **Despachar** | Pôr a entrega em rota com um entregador. |
| **Encerrada** | Entregue ou não entregue. |

## 3. Entregador

1. É da unidade. Quem entrega para duas unidades tem um cadastro em cada uma.
2. Não se apaga, desativa-se. O inativo sai da escolha de quem leva e continua nas entregas que fez;
   pode ser reativado.
3. Desativar não mexe no que ele já está levando: a entrega em rota termina normalmente.

## 4. Estados da entrega

```
pendente ──► em rota ──► entregue
    │           │
    └───────────┴──────► não entregue (com motivo)
```

1. Despachar exige um entregador **ativo** da mesma unidade.
2. Não entregue exige motivo, de uma lista fechada: cliente ausente, endereço não encontrado, cliente
   recusou, cancelada, outro. Vale também a partir de pendente, porque o pedido pode ser cancelado
   antes de sair.
3. Entrega encerrada não muda mais. Nova tentativa é uma entrega nova.
4. Enquanto não encerra, cliente, valor e observação podem ser corrigidos.
5. Qualquer outra mudança de estado é recusada.
6. Duas pessoas mexendo na mesma entrega não se atropelam: quem grava diz sobre qual versão decidiu, e
   a segunda gravação é recusada para que a pessoa olhe de novo.

## 5. Lista do dia

O dia é o do calendário no **fuso da unidade**, e a entrega pertence ao dia em que foi digitada. A
que foi digitada às 23h50 e ainda está em rota à 0h10 aparece na lista do dia anterior.

## 6. Quem pode

| | Dono | Gerente, nas unidades dele | RH, funcionário, admin da plataforma |
|---|---|---|---|
| Ver, cadastrar e mudar entregador e entrega | sim | sim | não |

O admin da plataforma alcança as entregas quando entra no restaurante como dono.

## 7. Dado pessoal do cliente

1. **O que é.** Nome, telefone e endereço do cliente, e a observação, que é texto livre sobre ele.
   O restaurante é o controlador; nós, operadores.
2. **Prazo de guarda: 90 dias**, contados de quando a entrega foi digitada. Depois disso o nome, o
   telefone, o endereço e a observação são apagados; a entrega fica, com valor, estado, motivo,
   horários e entregador, que é o que os relatórios usam.
3. **Por que 90.** A lei não dá um número: manda eliminar quando o dado deixa de ser necessário
   (LGPD, arts. 15, I, e 16). A necessidade depois da entrega é responder à reclamação, e o consumidor
   tem 30 dias para reclamar de produto não durável (CDC, art. 26, I); os outros 60 são folga para
   concluir o atendimento.
4. **O motivo da não entrega é lista fechada** para não virar mais um campo com dado do cliente.
5. **Nunca em log**, nem em endereço de rota ou parâmetro de busca, que o servidor registra. As
   mensagens de erro dizem qual campo está errado, e não o que foi digitado.
6. Apagar é um comando de operação, que ainda não roda sozinho (`docs/runbooks/operate-pilot.md`).
   As cópias de segurança guardam o que tinham, e o prazo delas ainda não foi decidido.
7. Nome e telefone do entregador também são dado pessoal, com outra finalidade: ficam enquanto o
   restaurante precisar saber quem fez cada entrega. O prazo deles não está decidido.

## 8. O que vem depois

- **Saída com várias paradas** (12.3): junta entregas de um entregador numa ordem. Quem despacha passa
  a ser a saída; os estados são os mesmos. O link do Google Maps leva o endereço do cliente a um
  terceiro: a Stage decide como, e avisa.
- **Link do entregador** (12.4): ele mesmo encerra a entrega. Os estados não dependem de quem age.
- **Entregas vindas do PDV** (12.5): seguem as mesmas regras e o mesmo prazo. Uma nova sincronização
  não pode trazer de volta o que já foi apagado, e o dia da venda não é o desta lista (§5).

## 9. Fontes

- BRASIL. **Lei nº 13.709/2018** (LGPD), arts. 6º, III; 15, I; 16.
  <https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm>. Acesso em: 28 dez. 2026.
- BRASIL. **Lei nº 8.078/1990** (CDC), arts. 26, I e §§ 1º e 2º; 27.
  <https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm>. Acesso em: 28 dez. 2026.
