---
title: Domínio inventory/stock-ledger — insumos, lançamentos e saldo (teoria canônica)
description: Camada teórica do subdomínio stock-ledger do BC inventory — insumo, unidade de medida, livro de lançamentos, contagem, estorno, saldo negativo e acesso
when-use: Consultar antes de escrever qualquer Stage do Step 9 que lance, leia ou corrija estoque, e antes de criar um tipo novo de lançamento
keywords: [domain, inventory, stock-ledger, estoque, insumo, unidade-de-medida, lancamento, saldo, contagem, perda, estorno, saldo-negativo, lingua-ubiqua]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: inventory
subdomain: stock-ledger
references:
  - ../../adr/9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md
  - ../../adr/9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ./recipes.md
---

# Domínio inventory/stock-ledger — insumos, lançamentos e saldo

> **Camada teórica**: o *o quê* e o *porquê*. Tabela, rota e código moram na Stage. As decisões
> estão no [ADR 9.2.0001](../../adr/9_2_0001-stock-balance-is-read-from-the-last-ledger-line.md)
> (livro e saldo) e no
> [ADR 9.2.0002](../../adr/9_2_0002-one-unit-permission-covers-stock-and-renaming-is-the-owners.md)
> (acesso).

## 1. Propósito e escopo

Saber quanto há de cada insumo em cada unidade do restaurante, e por que há essa quantidade.

Ficam fora: custo médio, lote, validade e transferência entre unidades. O produto vendido é do BC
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
| **Estorno** | O lançamento que desfaz uma entrada ou perda lançada errado. |
| **Saldo** | O saldo depois do último lançamento do livro; sem lançamento, zero. |

## 3. Insumo e quantidade

1. O nome é único no restaurante e guardado como foi digitado.
2. **A unidade de medida não muda.** Trocar kg por g mudaria o sentido de todo o histórico. Insumo
   cadastrado com a medida errada, ainda sem lançamento nem ficha técnica, se apaga e se cadastra de novo.
3. Insumo com lançamento em qualquer unidade não se apaga, nem o que está em alguma ficha técnica
   ([`recipes.md`](./recipes.md) §3).
4. A quantidade é decimal exata, com as casas da medida: três para kg e l, nenhuma para g e ml, duas
   para peça (existe meia peça). **Casa a mais é recusada, não arredondada.**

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
| Cadastrar insumo, apagar o que não tem lançamento nem está em ficha técnica | sim | sim | não |
| Renomear insumo | sim | não: o nome vale para todas as unidades | não |

O admin da plataforma alcança o estoque quando entra no restaurante como dono.

## 8. Origens de fora

A nota de compra e a venda do dia também viram lançamento. Cada uma traz o próprio tipo e a chave que
impede a mesma origem de entrar duas vezes. Refazer um dia é estornar e lançar de novo, e a Stage que
o fizer decide o que acontece quando houve contagem no meio (§5.3).
