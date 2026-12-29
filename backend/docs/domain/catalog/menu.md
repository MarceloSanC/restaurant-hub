---
title: Domínio catalog/menu — o cardápio digital (teoria canônica)
description: Camada teórica do cardápio — preço, descrição, ordem, o que aparece, esgotado por unidade, edição concorrente, quem acessa e o que a fachada mostra ao cliente
when-use: Consultar antes de mexer em preço, ordem ou esgotado e antes das Stages que leem o cardápio (11.4 pedido do cliente, 11.5 envio ao PDV)
keywords: [domain, catalog, cardapio, preco, ordem, esgotado, unidade, fachada, operate-menu]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: catalog
subdomain: menu
references:
  - ./products.md
  - ../identity/tenancy-and-access.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/11_3_0001-menu-data-has-its-own-row-and-version-and-sold-out-is-a-row-per-unit.md
  - ../../adr/11_3_0002-price-under-manage-products-and-sold-out-under-operate-menu.md
---

# Domínio catalog/menu — o cardápio digital

## 1. Propósito e limites

O cardápio diz o que o restaurante oferece hoje, por quanto e em que ordem. Parte dos produtos do
cadastro ([`products.md`](./products.md)).

Fora da v1: foto, complementos, promoções e preço diferente por unidade. A página do cliente é da
Stage 11.4.

## 2. Língua ubíqua

| Termo | Significado |
|---|---|
| **Item de cardápio** (`MenuItem`) | Preço, descrição, ordem e "no cardápio" de um produto. Vale em todas as unidades. |
| **No cardápio** (`on_menu`) | O restaurante quer oferecer o produto. Diferente de **ativo**, que é do cadastro. |
| **Ordem** (`position`) | Número de 0 a 9999; o menor vem primeiro. |
| **Esgotado** (`sold_out`) | Acabou **numa unidade**. Não muda as outras. |

## 3. Regras

1. **Aparece** o produto que está ativo, no cardápio **e** com preço. Faltando um dos três, não aparece.
2. **Preço** é exato, em reais, com até duas casas, de zero a 99.999,99. Casa a mais é recusada, não
   arredondada. **Zero é preço** (cortesia); sem preço é ausência.
3. **Descrição** é opcional, até 500 caracteres.
4. **Ordem:** pelo número, com empate por nome. Os produtos saem por grupo, e o grupo ocupa o lugar do
   primeiro produto dele. Quem não tem grupo forma um grupo sem nome.
5. **Produto novo nasce fora do cardápio** e sem preço.
6. **Duas pessoas editando o cardápio do mesmo produto:** vale a primeira; a segunda é recusada e relê.
   Editar o cadastro não disputa com editar o cardápio.
7. **O esgotado aparece marcado**, não some, e fica até alguém desmarcar. Marcar de novo o já marcado
   não muda nada. Pode ser marcado em qualquer produto do restaurante; fora do cardápio, a marca fica
   guardada e reaparece quando ele voltar.

## 4. Quem acessa

| Ação | Quem | Alcance |
|---|---|---|
| Ver e editar preço, descrição, ordem e "no cardápio" | dono e gerente (`manage_products`) | o restaurante |
| Ver o cardápio de uma unidade e marcar esgotado nela | dono, gerente, RH e funcionário (`operate_menu`) | as unidades de cada um |

O admin da plataforma só entra agindo como dono
([ADR 11.3.0002](../../adr/11_3_0002-price-under-manage-products-and-sold-out-under-operate-menu.md)).

## 5. O que os outros módulos leem

`CatalogReadFacade.read_unit_menu` devolve o cardápio de uma unidade para quem o mostra ao **cliente
final**: id do produto, nome, descrição, preço e esgotado, por grupo e em ordem. Código do PDV,
versão, produto desativado, fora do cardápio ou sem preço não saem. Não autoriza e não confere se a
unidade existe: quem consome já a resolveu. O pedido copia nome e preço quando é feito
([ADR 0.0.0034](../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md) §4).
