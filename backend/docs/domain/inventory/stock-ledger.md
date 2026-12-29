---
title: Domínio inventory/stock-ledger — insumos, lançamentos e saldo (teoria canônica)
description: Camada teórica do subdomínio stock-ledger do BC inventory — insumo, unidade de medida, livro de lançamentos, contagem, estorno, saldo negativo, nota de compra, venda do dia e acesso
when-use: Consultar antes de escrever qualquer Stage do Step 9 que lance, leia ou corrija estoque, e antes de criar um tipo novo de lançamento
keywords: [domain, inventory, stock-ledger, estoque, insumo, unidade-de-medida, lancamento, saldo, contagem, perda, estorno, saldo-negativo, nota-de-compra, venda-do-dia, baixa, item-de-fornecedor, fator, nao-e-estoque, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-29
bounded_context: inventory
subdomain: stock-ledger
references:
  - ../../adr/9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md
  - ../../adr/9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md
  - ../../adr/9_3_0001-read-the-nfe-xml-with-defusedxml-and-accept-only-authorized-purchases.md
  - ../../adr/9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md
  - ../../adr/9_4_0002-supplier-item-link-belongs-to-the-unit.md
  - ../../adr/9_4_0003-an-item-that-is-not-stock-is-marked-kept-on-the-invoice-and-never-posted.md
  - ../../adr/9_6_0001-redoing-a-sales-day-replaces-its-depletion-and-a-count-closes-the-ingredient.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md
  - ./recipes.md
  - ./replenishment.md
---

# Domínio inventory/stock-ledger — insumos, lançamentos e saldo

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão no [ADR 9.2.0001](../../adr/9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md)
> (livro e saldo), no
> [ADR 9.2.0002](../../adr/9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md)
> (acesso), no
> [ADR 9.3.0001](../../adr/9_3_0001-read-the-nfe-xml-with-defusedxml-and-accept-only-authorized-purchases.md)
> (leitura da nota), no
> [ADR 9.4.0001](../../adr/9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md)
> (entrada e saída da nota), no
> [ADR 9.4.0002](../../adr/9_4_0002-supplier-item-link-belongs-to-the-unit.md) (ligação do item), no
> [ADR 9.4.0003](../../adr/9_4_0003-an-item-that-is-not-stock-is-marked-kept-on-the-invoice-and-never-posted.md)
> (item que não é estoque) e no
> [ADR 9.6.0001](../../adr/9_6_0001-redoing-a-sales-day-replaces-its-depletion-and-a-count-closes-the-ingredient.md)
> (baixa pela venda do dia).

## 1. Propósito e escopo

Saber quanto há de cada insumo em cada unidade do restaurante, e por que há essa quantidade.

Ficam fora: custo médio, lote, validade, contas a pagar e transferência entre unidades. O produto vendido é do BC
`catalog`; a venda, do `pos` ([ADR 0.0.0034](../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Insumo** | O que o restaurante compra e consome (tomate, azeite, guardanapo). É do **restaurante**: um cadastro, visto por todas as unidades. |
| **Unidade de medida** | Em que o insumo é contado: kg, g, l, ml ou peça. Não confundir com **unidade**, que é a filial. |
| **Livro** | A sequência de lançamentos de **um insumo em uma unidade**, numerada 1, 2, 3… |
| **Lançamento** | Uma linha do livro: tipo, variação com sinal, saldo depois dela, quem, quando e observação. |
| **Entrada** | O que chegou. Soma. |
| **Perda** | O que estragou, quebrou ou sumiu. Tira. |
| **Contagem** | O que há na prateleira agora. O saldo **passa a ser** o contado. |
| **Estorno** | O lançamento que desfaz uma entrada, uma perda, o item de uma nota ou a baixa de um dia. |
| **Nota de compra** | A NF-e do fornecedor, identificada pela **chave de acesso**. Dá entrada em todos os seus itens de estoque de uma vez. |
| **Item de fornecedor** | O produto como o fornecedor o vende: o CNPJ (ou CPF) dele, o código e a unidade de venda ("CX"). |
| **Ligação** | Diz que insumo um item de fornecedor é, e o **fator**: quanto da medida do insumo há em uma unidade de venda (caixa de 20 kg, fator 20). |
| **Não é estoque** | A marca de quem recebe a nota para o item que não é insumo: frete, produto de limpeza, utensílio. |
| **Item pendente** | Item da nota sem ligação que sirva e sem a marca "não é estoque". Enquanto houver um, a nota não entra. |
| **Baixa do dia** | O que a venda de um dia consumiu de cada insumo, pela ficha técnica. Tira, e aponta o dia vendido. |
| **Saldo** | O saldo depois do último lançamento do livro; sem lançamento, zero. |

## 3. Insumo e quantidade

1. O nome é único no restaurante e guardado como foi digitado.
2. **A unidade de medida não muda.** Trocar kg por g mudaria o sentido de todo o histórico. Insumo
   cadastrado com a medida errada, ainda sem lançamento nem ficha técnica, se apaga e se cadastra de novo.
3. Insumo com lançamento em qualquer unidade não se apaga, nem o que está em alguma ficha técnica
   ([`recipes.md`](./recipes.md) §3).
4. A quantidade é decimal exata, com as casas da medida: três para kg e l, nenhuma para g e ml, duas
   para peça (existe meia peça). **Casa a mais digitada é recusada, não arredondada.** Só a
   conversão da nota (§8.3) e a baixa da venda (§9.1) arredondam.

## 4. O livro

1. O livro só cresce: lançamento gravado não muda e não some.
2. O saldo é consequência do livro, e nunca um número à parte.
3. Lançamentos simultâneos no mesmo livro entram um depois do outro; cada um parte do saldo que o
   anterior deixou. Livros diferentes não se esperam.
4. Entrada e perda têm quantidade maior que zero.
5. Todo lançamento guarda a conta que lançou e o instante em que foi gravado. Não existe lançamento
   com data passada.
6. **Repetir o envio de uma entrada ou perda não lança de novo**, se quem envia deu a ele uma chave: a
   repetição recebe o lançamento já gravado e não avisa de novo. A chave é do livro, e com outro tipo,
   quantidade ou observação é recusada. Sem chave, cada envio lança.
7. **O histórico, a lista de notas e a consulta da baixa do dia dizem o nome de quem lançou, recebeu,
   estornou ou baixou** ([ADR 0.0.0039](../../adr/0_0_0039-an-account-has-an-optional-name-shown-to-whoever-reads-what-it-recorded.md)).
   O livro guarda só a conta: o nome é o de hoje, lido de `identity`, e conta sem nome fica sem nome.

## 5. Contagem e correção

1. A contagem grava o contado **e** a diferença para o saldo do instante em que entrou: a diferença é
   a informação que a gestão procura. Diferença zero também se grava, porque diz que alguém conferiu.
2. O estorno desfaz a quantidade inteira, uma vez só. Contagem e estorno não se estornam: conta-se de
   novo, ou lança-se de novo.
3. **Lançamento anterior a uma contagem não se estorna.** Exemplo: entrou 100 em vez de 10, e a
   contagem achou 10. O saldo já está certo; o estorno o levaria a -90.

## 6. Saldo negativo

O saldo pode ficar negativo, e isso é um aviso, não um erro: alguém usou o que não foi lançado como
entrada. Recusar a perda esconderia um fato verdadeiro. A contagem é que acerta. Quantidade contada
nunca é negativa.

## 7. Quem pode

| | Dono | Gerente, nas unidades dele | RH, funcionário, admin da plataforma |
|---|---|---|---|
| Ver, lançar, contar, estornar | sim | sim | não |
| Conferir, receber e estornar nota; ligar item de fornecedor, ou marcá-lo como "não é estoque" | sim | sim | não |
| Baixar, refazer e consultar a venda do dia | sim | sim | não |
| Cadastrar insumo, apagar o que não tem lançamento nem está em ficha técnica | sim | sim | não |
| Renomear insumo | sim | não: o nome vale para todas as unidades | não |

O admin da plataforma alcança o estoque quando entra no restaurante como dono.

## 8. Nota de compra

1. **Entra inteira ou não entra.** Cada item vira um lançamento do tipo nota, salvo o que não é
   estoque (item 7); com um item pendente, nada é gravado e a recusa diz quais faltam.
2. **Entra uma vez no restaurante**, em qualquer unidade, inclusive com dois envios ao mesmo tempo.
3. O que entra é a quantidade vendida vezes o fator. A conta é exata e arredonda **uma vez, no fim**,
   para as casas da medida; no meio exato, para o algarismo par. Se o resultado for zero, o item fica
   pendente.
4. A ligação é da unidade e fica para a próxima nota. Ligar de novo substitui, e só vale para as
   notas seguintes. Apagado o insumo, a ligação some, e o item volta a ficar pendente.
5. **Sai inteira, por estorno.** O lançamento de um item não se estorna sozinho. Estornada, a mesma
   nota pode entrar de novo: é assim que se corrige a que entrou na unidade errada. Se algum insumo
   dela foi contado depois, a nota não se estorna (§5.3).
6. Só entra nota autorizada de venda normal. Devolução, ajuste e complemento não são mercadoria que
   chegou deste fornecedor: lança-se à mão. Nota cancelada pelo fornecedor depois de entrar não é
   percebida; quem souber, estorna.
7. **O item que não é estoque nunca lança no livro**, e fica guardado na nota como ela o escreveu. A
   marca é escolha de alguém: item sem ligação e sem marca continua pendente. Ela tem o alcance da
   ligação (a unidade e o item do fornecedor), vem pronta na próxima nota, e uma substitui a outra: o
   item nunca está ligado e marcado. Desfeita a marca, o item volta a ficar pendente. A nota só com
   itens assim também entra, sem lançamento. Mudar a marca não muda a nota que já entrou.

## 9. Venda do dia

1. **A baixa é o vendido vezes a ficha técnica** ([`recipes.md`](./recipes.md) §4), por unidade e por
   dia inteiro. A conta é exata e arredonda uma vez, no total de cada insumo, como na nota (§8.3). O
   total que some no arredondamento não vira lançamento.
2. **Refazer o dia substitui, não soma**, inclusive com dois pedidos ao mesmo tempo. O insumo que não
   mudou fica como está; no que mudou, a baixa anterior é estornada e entra uma nova. A baixa de um
   insumo não se estorna sozinha: corrige-se a venda ou a ficha, e refaz-se o dia.
3. **Vale o que há agora:** a venda importada, o produto de cada código e a ficha. Mudar a ficha não
   muda a baixa feita; refazer usa a ficha atual.
4. **A contagem encerra o insumo naquele dia.** Quem contou depois do dia viu a prateleira já sem o
   que foi vendido: a baixa desse insumo não é feita nem corrigida, e a dos outros segue. Exemplo:
   conta-se 7 kg de manhã, e a venda de ontem é importada à tarde; o saldo continua 7. Por insumo, e
   não o dia inteiro como na nota (§8.5), porque refazer é uma operação só e nada entra duas vezes.
5. O dia acaba às 05:00 da manhã seguinte, no fuso da unidade. **Contagem feita no fechamento, antes
   disso, não é reconhecida**, e a primeira baixa tira o consumo por cima dela; a contagem seguinte
   acerta. Se o dia foi baixado antes de acabar, vale o instante dessa primeira baixa: o insumo contado
   depois dela fica como a contagem deixou, sem desconto em dobro, e o que ele gastar até o fim do dia só
   entra na contagem seguinte. A tela avisa que a baixa é parcial.
6. O que foi vendido sem produto ligado ao código, ou sem ficha, não baixa e **vem listado com o
   motivo**. Não derruba o dia.
7. Dia que ninguém importou não se baixa. Dia importado sem venda desfaz a baixa que houver.
8. A baixa conta para o aviso de reposição ([`replenishment.md`](./replenishment.md) §4), como todo tipo
   de lançamento. O estorno e a baixa nova de um dia refeito vão na mesma gravação, e avisam uma vez.

