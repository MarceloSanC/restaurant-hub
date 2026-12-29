---
title: Domínio delivery/own-deliveries — entregadores e entregas próprias (teoria canônica)
description: Camada teórica do subdomínio own-deliveries do BC delivery — entregador, entrega digitada, estados, motivo da não entrega, saída com paradas, link do entregador, link do mapa, lista do dia, pedidos trazidos do PDV, acesso e prazo de guarda do dado do cliente
when-use: Consultar antes de escrever qualquer Stage do Step 12 que crie, mude ou liste entrega ou entregador, e antes de guardar, exibir ou registrar em log dado de cliente final
keywords: [domain, delivery, own-deliveries, entrega, entregador, estado, transicao, motivo, saida, parada, link-do-entregador, mapa, valor-a-receber, lista-do-dia, pdv, importacao, fuso, lgpd, retencao, dado-pessoal, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
bounded_context: delivery
subdomain: own-deliveries
references:
  - ../../adr/12_1_0001-delivery-states-move-forward-under-a-version.md
  - ../../adr/12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md
  - ../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md
  - ../../adr/12_3_0001-a-run-copies-the-outcome-the-delivery-decided.md
  - ../../adr/12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md
  - ../../adr/13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md
  - ../../adr/12_5_0001-pdv-delivery-orders-enter-once-and-never-overwrite-the-delivery.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
---

# Domínio delivery/own-deliveries — entregadores e entregas próprias

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão no [ADR 12.1.0001](../../adr/12_1_0001-delivery-states-move-forward-under-a-version.md)
> (estados e versão), no
> [ADR 12.1.0002](../../adr/12_1_0002-customer-data-is-kept-for-90-days-and-never-logged.md)
> (dado do cliente), no
> [ADR 12.2.0001](../../adr/12_2_0001-one-unit-permission-and-the-unit-calendar-day.md)
> (acesso e dia), no
> [ADR 12.3.0001](../../adr/12_3_0001-a-run-copies-the-outcome-the-delivery-decided.md) (saída), no
> [ADR 12.4.0001](../../adr/12_4_0001-the-run-link-opens-one-run-and-settles-its-stops.md)
> (link do entregador) e no
> [ADR 12.5.0001](../../adr/12_5_0001-pdv-delivery-orders-enter-once-and-never-overwrite-the-delivery.md)
> (pedidos do PDV).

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
| **Saída** | Uma viagem de **um entregador** com uma ou mais entregas da mesma unidade, em ordem. |
| **Parada** | O lugar de uma entrega na saída. Depois do desfecho, guarda o que aconteceu ali. |
| **Saída aberta** | Em montagem ou em rota. |
| **Link do entregador** | O que abre, no celular e sem login, **uma saída** para quem a leva. |
| **Pedido do PDV** | Um pedido de entrega própria registrado no caixa. Trazido, vira uma entrega pendente. |

## 3. Entregador

1. É da unidade. Quem entrega para duas unidades tem um cadastro em cada uma.
2. Não se apaga, desativa-se. O inativo sai da escolha de quem leva e continua nas entregas que fez;
   pode ser reativado.
3. Desativar não mexe no que ele já está levando: a entrega em rota termina normalmente.
4. **Repetir o envio do cadastro não cria outro entregador**, se quem envia deu a ele uma chave. Vale a
   mesma regra da entrega (§4.7).

## 4. Estados da entrega

```
pendente ──► em rota ──► entregue
    │           │
    └───────────┴──────► não entregue (com motivo)

não entregue ──► pendente   (só ao entrar em outra saída, §8)
```

1. Despachar exige um entregador **ativo** da mesma unidade.
2. Não entregue exige motivo, de uma lista fechada: cliente ausente, endereço não encontrado, cliente
   recusou, cancelada, outro. Vale também a partir de pendente, porque o pedido pode ser cancelado
   antes de sair.
3. A entregue não muda mais. A não entregue só volta a pendente ao entrar em outra saída (§8), que é a
   nova tentativa da mesma entrega.
4. Enquanto não encerra, cliente, valor e observação podem ser corrigidos.
5. Qualquer outra mudança de estado é recusada.
6. Duas pessoas mexendo na mesma entrega não se atropelam: quem grava diz sobre qual versão decidiu, e
   a segunda gravação é recusada para que a pessoa olhe de novo.
7. **Repetir o envio não cria outra entrega**, se quem envia deu a ele uma chave: a repetição recebe a
   entrega já criada, como está agora. A chave é da unidade, e com outro cliente, valor ou observação é
   recusada, enquanto a entrega não mudou. Sem chave, cada envio é uma entrega.

## 5. Lista do dia

O dia é o do calendário no **fuso da unidade**, e a entrega pertence ao dia em que foi digitada. A
saída segue a mesma regra, pelo momento em que foi aberta. A nova tentativa não muda o dia da entrega.

**A lista de hoje traz também, à parte, o que ainda está aberto de dias anteriores**: a entrega
pendente ou em rota e a saída em montagem ou em rota. A saída que foi para a rua às 23h continua na
tela às 0h01, e o dia dela não muda. A lista de um dia passado não tem essa parte.

O que foi esquecido aberto não tem prazo para sumir. Vêm no máximo as 50 mais recentes, com o total
de todas: encerradas estas, aparecem as mais antigas.

## 6. Quem pode

| | Dono | Gerente, nas unidades dele | RH, funcionário, admin da plataforma |
|---|---|---|---|
| Ver, cadastrar e mudar entregador, entrega e saída; trazer os pedidos do PDV | sim | sim | não |

O admin da plataforma alcança as entregas quando entra no restaurante como dono. O entregador não tem
conta: o que ele alcança é o do link (§9).

## 7. Dado pessoal do cliente

1. **O que é.** Nome, telefone e endereço do cliente, e a observação, que é texto livre sobre ele.
   O restaurante é o controlador; nós, operadores.
2. **Prazo de guarda: 90 dias**, contados de quando a entrega foi digitada. Depois disso o nome, o
   telefone, o endereço e a observação são apagados; a entrega fica, com valor, estado, motivo,
   horários e entregador, que é o que os relatórios usam. O número do pedido no PDV também fica, para ele não
   voltar (§10); aqui não identifica ninguém, mas no PDV leva ao cliente.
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
8. **Link do mapa.** Cada parada tem um link do Google Maps só com o endereço: nome, telefone,
   observação e valor não vão. O servidor não manda nada ao Google; quem abre o link manda o endereço.
   O nome escrito dentro do endereço iria junto. O aviso de privacidade do restaurante deve dizer isso.

## 8. Saída

```
em montagem ──► em rota ──► encerrada
     │
     └──► cancelada
```

1. Leva entregas pendentes, ou não entregues que vão tentar de novo, todas da unidade do entregador,
   que precisa estar **ativo**. São no máximo 50 paradas, na ordem que a pessoa escolheu. Quem monta
   diz que versão viu de cada entrega. A que já teve o dado do cliente apagado (§7) não entra, e
   também não sai: nem na saída, nem sozinha.
2. Uma entrega está em **no máximo uma saída aberta**, também quando dois pedidos chegam juntos.
3. Entregador, ordem e paradas mudam só em montagem. Cancelar a montagem solta as entregas.
4. Sair põe todas as entregas em rota. Se uma delas mudou no meio, nenhuma sai.
5. O último desfecho encerra a saída. Só depois disso a não entregue pode ir em outra.
6. **O estado é da entrega.** A parada copia o desfecho e o guarda, mesmo que a entrega tente de novo.
7. Despachar uma entrega sozinha é abrir uma saída de uma parada, já em rota. Encerrar a entrega pela
   rota dela ou pela da parada dá no mesmo. Cancelar uma pendente a tira da saída em montagem.
8. O que não fica guardado: o motivo de uma tentativa que falhou antes de a entrega estar em uma saída
   que saiu, se ela tentar de novo.

## 9. Link do entregador

1. Quem monta a saída gera o link, em montagem ou em rota, e o entrega ao entregador. Gerar outro invalida
   o anterior na hora; também dá para revogar. O link só aparece ao ser gerado: perdido, gera-se outro.
2. **Abre uma saída só.** Mostra as paradas na ordem, com cliente, endereço, telefone, valor a receber,
   observação e mapa, e deixa marcar cada uma como entregue ou não entregue, com o motivo do §4. Em
   montagem, só mostra.
3. **Vence com a saída**: encerrada ou cancelada, ou se a montagem passou para outro entregador. Daí em
   diante nenhum dado do cliente sai por ele. Link vencido, trocado, revogado ou inventado recebe a mesma
   resposta.
4. **Um desfecho por parada.** Se a equipe e o entregador marcam ao mesmo tempo, vale o primeiro, e quem
   marcou diferente é avisado. Marcar de novo o mesmo desfecho não é erro, nem depois de o último ter
   encerrado a saída.
5. A parada guarda **por onde** foi marcada: pela equipe ou pelo link. O link não é uma conta e não diz que
   pessoa o usou.
6. O restaurante suspenso por falta de pagamento não põe saída em rota nem gera link, mas o entregador que
   já está na rua termina de marcar
   ([ADR 13.4.0001](../../adr/13_4_0001-a-suspended-restaurant-only-reads-through-one-write-gate.md)).
7. Quem recebe o link encaminhado vê os clientes daquela saída enquanto ela está aberta. Encerrar a saída,
   trocar ou revogar o link acaba com isso.

## 10. Pedidos trazidos do PDV

1. **Uma pessoa pede**, por unidade, os pedidos de hoje ou de ontem no fuso da unidade. Ontem existe para
   quem fecha depois da meia-noite. Nada vem sozinho.
2. Só entra a **entrega própria** da loja ligada à unidade. A do iFood, a retirada e a mesa ficam fora.
3. **Cada pedido entra uma vez.** Trazer de novo, ou duas pessoas ao mesmo tempo, não duplica nem desfaz edição ou
   desfecho. O que mudar no PDV depois não chega aqui, exceto o cancelamento. O pedido cujo dado já foi apagado (§7) não volta.
4. A entrega conta como digitada na hora em que veio: o dia dela (§5) e o prazo de guarda (§7) correm daí, e
   não da venda.
5. **O valor a receber é a soma dos itens não cancelados. O PDV não informa se já foi pago**, e a taxa de entrega só entra se
   for um item: a pessoa confere antes de despachar.
6. **Fica de fora, com o motivo**, o pedido sem endereço, com endereço que não cabe na entrega, sem nome de cliente, com dado que a
   entrega recusa ou que ainda aguarda pagamento. Corrigido no PDV, ele entra na próxima vez. Telefone inválido não
   impede: a entrega entra sem ele.
7. A hora combinada do pedido agendado vai no começo da observação.
8. **Venda cancelada no PDV:** a entrega pendente é encerrada como cancelada e sai da saída em montagem. Se já estava
   em rota ou entregue, a resposta avisa e nada muda. O cancelamento age só na primeira vez que é visto: se
   alguém puser a entrega em outra saída depois disso, a próxima importação não a encerra.
9. **Limites.** O cancelamento só é visto ao trazer o dia em que o pedido foi registrado. O pedido agendado para daqui a
   dias tem de ser trazido até o dia seguinte ao do registro, e aparece na lista do dia em que veio. O que já foi digitado à mão
   entra de novo, como outra entrega.
10. Do cliente vêm só nome, telefone, endereço e observação de entrega. Documento, e-mail e a observação de preparo
   não são lidos.

## 11. O que vem depois

- **Prova com a chave real** (10.6): o que se supôs dos pedidos do Eyemobile está em
  [`daily-sales.md`](../pos/daily-sales.md) §8, itens P1 a P7.

## 12. Fontes

- BRASIL. **Lei nº 13.709/2018** (LGPD), arts. 6º, III; 15, I; 16.
  <https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm>. Acesso em: 28 dez. 2026.
- GOOGLE. **Maps URLs: Get started**.
  <https://developers.google.com/maps/documentation/urls/get-started>. Acesso em: 28 dez. 2026.
- BRASIL. **Lei nº 8.078/1990** (CDC), arts. 26, I e §§ 1º e 2º; 27.
  <https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm>. Acesso em: 28 dez. 2026.
