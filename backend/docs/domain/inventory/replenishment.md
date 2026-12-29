---
title: Domínio inventory/replenishment — ponto de reposição e aviso (teoria canônica)
description: Camada teórica do subdomínio replenishment do BC inventory — ponto de reposição, quanto falta, cruzamento, aviso por e-mail, quem recebe e acesso
when-use: Consultar antes de mexer no ponto de reposição ou no aviso de estoque, e antes de criar um tipo novo de lançamento
keywords: [domain, inventory, replenishment, ponto-de-reposicao, saldo, quanto-falta, cruzamento, aviso, email, destinatario, manage-stock]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: inventory
subdomain: replenishment
references:
  - ./stock-ledger.md
  - ../../adr/9_7_0001-reorder-alert-is-derived-from-the-ledger-entry-and-sent-after-commit.md
---

# Domínio inventory/replenishment — ponto de reposição e aviso

> **Camada teórica**: o *o quê* e o *porquê*. As decisões estão no
> [ADR 9.7.0001](../../adr/9_7_0001-reorder-alert-is-derived-from-the-ledger-entry-and-sent-after-commit.md).

## 1. Propósito e limites

Dizer o que precisa ser comprado antes de acabar. Ficam fora: pedido de compra, sugestão de
quantidade e previsão de consumo. Insumo, lançamento e saldo estão em
[`stock-ledger.md`](./stock-ledger.md).

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Ponto de reposição** (`ReorderPoint`) | O saldo em que um insumo de **uma unidade** precisa ser comprado. |
| **Atingido** | O saldo está no ponto ou abaixo dele. |
| **Quanto falta** | Do saldo até o ponto; zero no ponto. Com saldo negativo, inclui o negativo. |
| **Cruzamento** | Uma gravação que leva o saldo de acima do ponto para o ponto ou abaixo dele. |
| **Aviso** | O e-mail de um cruzamento. |

## 3. O ponto

1. É da unidade: a mesma cerveja pode ter ponto 20 no centro e 50 na praia.
2. Usa a medida do insumo, com as casas dela, e não é negativo. **Zero vale**: é "avise quando acabar".
3. Insumo sem ponto não aparece na lista e não gera aviso.
4. É configuração, e não livro: muda e some sem histórico. Apagado o insumo, some junto.

## 4. O aviso

1. **Um por cruzamento.** Com ponto 5, sair de 8 para 5 avisa; sair de 5 para 3, não. Só volta a
   valer depois que o saldo passa **de** 5: repor até 5 exatos ainda é estar no ponto.
2. **Vale para todo lançamento**, de qualquer tipo, inclusive o estorno e a contagem que achou menos.
3. **Conta o resultado da gravação, e não o caminho.** Quem estorna e lança de novo, como ao refazer
   um dia de venda, faz as duas coisas numa gravação só; senão, o meio do caminho avisaria à toa.
4. Uma gravação que cruza vários pontos, como um dia de venda, manda **um** e-mail com todos.
5. Definir ou mudar o ponto não avisa: quem o define está vendo o saldo.
6. **O lançamento não depende do aviso.** Falha no envio não o desfaz nem o recusa, e o e-mail perdido
   não se reenvia. A lista é que diz sempre a verdade.

## 5. Quem pode e quem recebe

- Ver a lista, definir e tirar o ponto e ligar o aviso: quem cuida do estoque da unidade
  ([`stock-ledger.md`](./stock-ledger.md) §7).
- **O aviso nasce desligado, e cada pessoa liga o seu, em cada unidade.** Ninguém liga o de outro.
- Recebe quem ligou e, na hora do envio, tem conta ativa e ainda cuida do estoque da unidade. Quem
  perdeu o acesso para de receber sem que ninguém desligue nada.
- O admin da plataforma que entrou como dono pode ligar o aviso, mas não recebe: a conta dele não é
  do restaurante.
