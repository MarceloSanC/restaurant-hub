---
title: Domínio inventory/stock-ledger — insumos, lançamentos e saldo (teoria canônica)
description: Camada teórica do subdomínio stock-ledger do BC inventory — insumo, unidade de medida, livro de lançamentos, contagem, estorno, saldo negativo, nota de compra e acesso
when-use: Consultar antes de escrever qualquer Stage do Step 9 que lance, leia ou corrija estoque, e antes de criar um tipo novo de lançamento
keywords: [domain, inventory, stock-ledger, estoque, insumo, unidade-de-medida, lancamento, saldo, contagem, perda, estorno, saldo-negativo, nota-de-compra, item-de-fornecedor, fator, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: inventory
subdomain: stock-ledger
references:
  - ../../adr/9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md
  - ../../adr/9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md
  - ../../adr/9_3_0001-read-the-nfe-xml-with-defusedxml-and-accept-only-authorized-purchases.md
  - ../../adr/9_4_0001-an-invoice-enters-the-ledger-whole-and-once-and-leaves-whole.md
  - ../../adr/9_4_0002-supplier-item-link-belongs-to-the-unit.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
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
> (entrada e saída da nota) e no
> [ADR 9.4.0002](../../adr/9_4_0002-supplier-item-link-belongs-to-the-unit.md) (ligação do item).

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
| **Estorno** | O lançamento que desfaz uma entrada, uma perda ou o item de uma nota. |
| **Nota de compra** | A NF-e do fornecedor, identificada pela **chave de acesso**. Dá entrada em todos os seus itens de uma vez. |
| **Item de fornecedor** | O produto como o fornecedor o vende: o CNPJ (ou CPF) dele, o código e a unidade de venda ("CX"). |
| **Ligação** | Diz que insumo um item de fornecedor é, e o **fator**: quanto da medida do insumo há em uma unidade de venda (caixa de 20 kg, fator 20). |
| **Item pendente** | Item da nota sem ligação que sirva. Enquanto houver um, a nota não entra. |
| **Saldo** | O saldo depois do último lançamento do livro; sem lançamento, zero. |

## 3. Insumo e quantidade

1. O nome é único no restaurante e guardado como foi digitado.
2. **A unidade de medida não muda.** Trocar kg por g mudaria o sentido de todo o histórico. Insumo
   cadastrado com a medida errada, ainda sem lançamento nem ficha técnica, se apaga e se cadastra de novo.
3. Insumo com lançamento em qualquer unidade não se apaga, nem o que está em alguma ficha técnica
   ([`recipes.md`](./recipes.md) §3).
4. A quantidade é decimal exata, com as casas da medida: três para kg e l, nenhuma para g e ml, duas
   para peça (existe meia peça). **Casa a mais digitada é recusada, não arredondada.** Só a conversão
   da nota arredonda (§8.3).

## 4. O livro

1. O livro só cresce: lançamento gravado não muda e não some.
2. O saldo é consequência do livro, e nunca um número à parte.
3. Lançamentos simultâneos no mesmo livro entram um depois do outro; cada um parte do saldo que o
   anterior deixou. Livros diferentes não se esperam.
4. Entrada e perda têm quantidade maior que zero.
5. Todo lançamento guarda a conta que lançou e o instante em que foi gravado. Não existe lançamento
   com data passada.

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
| Conferir, receber e estornar nota; ligar item de fornecedor | sim | sim | não |
| Cadastrar insumo, apagar o que não tem lançamento nem está em ficha técnica | sim | sim | não |
| Renomear insumo | sim | não: o nome vale para todas as unidades | não |

O admin da plataforma alcança o estoque quando entra no restaurante como dono.

## 8. Nota de compra

1. **Entra inteira ou não entra.** Cada item vira um lançamento do tipo nota; com um item pendente,
   nada é gravado e a recusa diz quais faltam.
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

## 9. Outras origens de fora

A venda do dia também vai virar lançamento, com o próprio tipo e a chave que impede o mesmo dia de
entrar duas vezes. Refazer um dia é estornar e lançar de novo, e a Stage que o fizer decide o que
acontece quando houve contagem no meio (§5.3). As duas coisas vão na mesma gravação, e todo tipo novo
conta para o aviso de reposição ([`replenishment.md`](./replenishment.md) §4).
