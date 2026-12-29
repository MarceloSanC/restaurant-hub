---
title: Domínio ordering/table-orders — mesa, atendimento, pedido e fila da cozinha (teoria canônica)
description: Camada teórica do BC ordering — mesa e código do QR code, atendimento aberto e encerrado pela equipe, pedido com nome e preço copiados, estados, fila da cozinha, conta, acesso e envio ao caixa
when-use: Consultar antes de escrever qualquer Stage do Step 11 e antes de mudar estado de pedido, regra de encerramento, envio ao caixa, quem opera a cozinha ou o que o código da mesa abre
keywords: [domain, ordering, mesa, qr-code, atendimento, pedido, fila-da-cozinha, estado, conta, cardapio, caixa, pdv, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
bounded_context: ordering
subdomain: table-orders
references:
  - ../../adr/11_1_0001-orders-hang-from-an-attendant-opened-service-and-never-change-their-items.md
  - ../../adr/11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md
  - ../../adr/11_2_0001-one-row-lock-per-table-and-service-and-a-partial-unique-index.md
  - ../../adr/11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md
  - ../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md
---

# Domínio ordering/table-orders — mesa, atendimento, pedido e fila

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão no [ADR 11.1.0001](../../adr/11_1_0001-orders-hang-from-an-attendant-opened-service-and-never-change-their-items.md)
> (pedido e atendimento), no
> [ADR 11.1.0002](../../adr/11_1_0002-every-restaurant-role-operates-ordering-and-managers-manage-tables.md)
> (acesso), no [ADR 11.4.0001](../../adr/11_4_0001-the-table-code-names-the-restaurant-and-opens-only-the-current-service.md)
> (cliente sem login), no [ADR 11.5.0001](../../adr/11_5_0001-table-orders-reach-the-pdv-through-a-stored-submission.md)
> (envio ao caixa) e no [ADR 11.2.0001](../../adr/11_2_0001-one-row-lock-per-table-and-service-and-a-partial-unique-index.md)
> (concorrência e código).

## 1. Propósito e escopo

Saber o que cada mesa pediu, em que ponto está e quanto a conta soma.

Ficam fora: pagamento, divisão de conta, impressora, juntar ou trocar mesas. O cardápio é do BC
`catalog`; as chaves do PDV e a conversa com ele, do `pos`
([ADR 0.0.0034](../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Mesa** (`DiningTable`) | Lugar físico de uma unidade, com o nome que a equipe usa ("12", "Varanda 3"). |
| **Código da mesa** (`TableCode`) | O que o QR code colado na mesa carrega. Sorteado e trocável; não é o id da mesa. |
| **Atendimento** (`TableService`) | O período em que um grupo ocupa a mesa: abre com o atendente, encerra na conta. |
| **Pedido** (`Order`) | O que a mesa pediu **de uma vez**. Um atendimento tem quantos forem. |
| **Item** (`OrderItem`) | Um produto do pedido: nome, preço, quantidade e observação para a cozinha. |
| **Autor** (`OrderAuthor`) | Quem fez o pedido: o atendente, com a conta dele, ou a mesa. |
| **Fila da cozinha** | Os pedidos pendentes de uma unidade, do mais antigo para o mais novo. |
| **Pendente** | Recebido, em preparo ou pronto: ainda falta algo. |
| **Caixa** (`Till`) | O PDV do restaurante, visto pela equipe do salão. |
| **Envio** (`TillSubmission`) | O caminho de um pedido até o caixa: onde está e o que falta alguém fazer. |
| **Conta** | A soma dos pedidos do atendimento, sem os cancelados. |

## 3. Mesa

1. O nome é obrigatório, até 40 caracteres, e único na unidade, contando as desativadas.
2. **Mesa não se apaga, desativa-se**, e pode voltar: os atendimentos passados apontam para ela.
   Desativada, não abre atendimento. Com atendimento aberto, não se desativa.
3. O código é sorteado no cadastro. Ele não se deduz do nome, do id nem do código anterior.
4. Trocar o código invalida o QR code impresso na hora, inclusive com a mesa aberta. O atendimento em
   curso continua.

## 4. Atendimento

1. **Quem abre é a equipe.** É o que impede pedido falso de quem guardou a foto do QR code: sem
   atendimento aberto, a mesa não recebe pedido.
2. **Uma mesa tem no máximo um atendimento aberto**, mesmo que duas pessoas abram ao mesmo tempo.
3. Encerrar exige que nenhum pedido esteja pendente: entrega-se ou cancela-se antes. Assim a conta não
   fecha com prato na cozinha.
4. Encerrado, não recebe pedido e não reabre. O grupo seguinte é outro atendimento.
5. Quem abriu, quem encerrou e quando ficam gravados.

## 5. Pedido

1. Um pedido tem de 1 a 50 itens; cada item, de 1 a 99 unidades. O preço é decimal exato, em reais, com
   duas casas; casa a mais é recusada. Preço zero vale (cortesia).
2. **Nome e preço são copiados do cardápio na hora do pedido.** Mudar o cardápio depois não altera pedido
   já feito. Quem pede, equipe ou cliente, informa o produto e nunca o preço; esgotado ou fora do
   cardápio recusa o pedido inteiro.
3. **Os itens não mudam.** Quem quer mais faz outro pedido; quem desistiu cancela.
4. Os estados andam um passo de cada vez, sem volta:

   | De | Para |
   |---|---|
   | recebido | em preparo, cancelado |
   | em preparo | pronto, cancelado |
   | pronto | entregue, cancelado |
   | entregue, cancelado | — (finais) |

5. **Duas pessoas mudando o mesmo pedido:** vale a primeira. A segunda é recusada, relê e decide de novo.
   Sem isso, o cancelamento do salão e o "em preparo" da cozinha se apagariam.
6. Fica gravado quem mudou o estado por último, e quando.
7. O pedido feito pela mesa não tem conta de usuário: a autoria dele é a mesa do atendimento.
8. **Repetir o envio não cria outro pedido**, se quem envia deu a ele uma chave: a repetição recebe o
   pedido já feito, mesmo que o produto tenha esgotado depois. A mesma chave com outros itens é
   recusada. O celular do cliente sempre manda a chave; a tela da equipe pode não mandar, e então cada
   envio é um pedido.
9. **O atendimento e a fila da cozinha dizem o nome do atendente** ([ADR 0.0.0039](../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md)).
   O pedido guarda só a conta: o nome é o de hoje, lido de `identity`, e conta sem nome fica sem nome.
   O cliente na mesa não o vê.

## 6. Quem pode

| | Dono | Gerente | RH | Funcionário | Admin da plataforma |
|---|---|---|---|---|---|
| Ver mesas, abrir, encerrar, lançar pedido, tocar a fila | sim | nas unidades dele | nas unidades dele | nas unidades dele | não |
| Cadastrar, editar e desativar mesa, trocar o código | sim | nas unidades dele | não | não | não |

O admin da plataforma opera quando entra no restaurante como dono. O cliente não tem
conta: o acesso dele é o da seção 7.

## 7. O cliente na mesa, sem login

1. **O código da mesa diz tudo:** o restaurante, a unidade e a mesa saem dele. O cliente não informa
   nenhum dos três.
2. O código abre três coisas: ver o cardápio da unidade, pedir e acompanhar os pedidos **do atendimento
   aberto agora**, inclusive os que o atendente lançou. Sem atendimento aberto, só o cardápio.
3. O cliente do atendimento seguinte não vê os pedidos do anterior, e a tela esquecida aberta pelo
   anterior não pede na conta do seguinte.
4. Código inexistente, trocado, de mesa desativada ou de restaurante com o módulo desligado têm **a mesma
   resposta**. O módulo começa desligado, e só o dono o liga.
5. **O envio do cliente sempre leva a chave** da seção 5, regra 8.
6. O cliente vê prato, preço, observação, hora e estado. Não vê quem atende, nem id de pedido, unidade ou
   restaurante.
7. Há limite de requisições por minuto, por mesa e por endereço de rede. O código que não abre nada gasta um
   limite à parte: quem sorteia códigos no wi-fi do restaurante é barrado e não para as mesas.
8. **Limite conhecido:** quem guardou a foto do QR code vê e pede na mesa enquanto ela estiver aberta. Dono
   ou gerente trocam o código, e a equipe cancela o pedido falso.

## 8. O pedido no caixa

Vale só para a unidade ligada ao PDV quando o pedido é feito. Sem ligação, não há envio, erro nem pendência.

1. **O PDV fora do ar não para a mesa.** Pedir, preparar, entregar e encerrar não dependem dele. Quem envia é
   um comando que roda a cada minuto (`python -m restaurant_hub.cli send-table-orders`).
2. **Só se repete o que com certeza não entrou**, esperando cada vez mais, por seis horas.
3. **Resposta perdida é dúvida, e dúvida não se reenvia sozinha.** Uma pessoa olha o caixa e diz que o pedido
   está lá, ou pede para enviar de novo. Quem pede sem olhar pode duplicar: isso o sistema não impede.
4. A lista do caixa mostra cada pedido com o motivo e **uma** tarefa:

   | O que aconteceu | A tarefa |
   |---|---|
   | O PDV recusou, as seis horas acabaram ou nenhum item tem código | Digitar o pedido |
   | Item sem código do caixa; os outros foram | Digitar só os itens que ficaram de fora |
   | A resposta se perdeu | Conferir se está lá; achado, ainda se digitam os itens que ficaram de fora |
   | Cancelado aqui depois de enviado, ou de talvez ter entrado | Cancelar lá |
   | Falhou e vai se repetir, ou passou cinco minutos da hora de sair | Nenhuma, só esperar |

   Quem não quiser esperar **primeiro tira o pedido da fila** e depois digita. Digitar com ele na fila é pedir
   para que entre duas vezes.

   A lista vem vazia sem pendência e também sem envio. Quem opera pedidos lê à parte se os pedidos da
   unidade vão sozinhos ao caixa (`GET /units/{u}/till-sending`), pelo mesmo critério do lançamento. A
   resposta não diz por que não vão: a ligação com o PDV é assunto do dono.

5. **Cancelado antes de sair não vai.** Depois, o sistema não consegue cancelar no PDV: só avisa.
6. Quem opera pedidos vê a lista e dá a tarefa por feita. Fica gravado quem foi. Se outra pessoa agiu antes, a
   segunda é avisada e relê.
7. Vão ao PDV a mesa, o código, o preço e a quantidade. A observação não vai: é texto livre do cliente.
8. O envio nasce desligado no servidor até a conferência com a chave real
   ([`daily-sales.md`](../pos/daily-sales.md) §9).
