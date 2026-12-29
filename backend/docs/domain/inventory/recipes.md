---
title: Domínio inventory/recipes — ficha técnica e consumo pela venda (teoria canônica)
description: Camada teórica do subdomínio recipes do BC inventory — ficha técnica do produto, quantidade por porção, ficha vazia, edição concorrente, insumo em uso, consumo pela venda e acesso
when-use: Consultar antes de mexer na ficha técnica, na remoção de insumo ou na baixa do estoque pela venda
keywords: [domain, inventory, recipes, ficha-tecnica, insumo, porcao, consumo, versao, produto-sem-ficha, manage-products]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: inventory
subdomain: recipes
references:
  - ./stock-ledger.md
  - ../catalog/products.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/9_1_0002-manage-products-for-owner-and-manager.md
  - ../../adr/9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md
---

# Domínio inventory/recipes — a ficha técnica dos produtos

> **Camada teórica**: o *o quê* e o *porquê*. As decisões estão no
> [ADR 9.5.0001](../../adr/9_5_0001-a-recipe-is-replaced-whole-under-a-version-and-guarded-by-manage-products.md).

## 1. Propósito e limites

Dizer quanto de cada insumo sai do estoque quando se vende um produto. O único uso, na v1, é
transformar venda em consumo.

Ficam fora: preparo intermediário (molho, massa), custo do prato e a baixa em si, que está em
[`stock-ledger.md`](./stock-ledger.md) §9, com o insumo e a unidade de medida. O produto é do
`catalog`.

## 2. Língua ubíqua

| Termo | Definição |
|---|---|
| **Ficha técnica** (`Recipe`) | Os insumos de **um produto** e a quantidade de cada um, por porção vendida. É do restaurante: vale em todas as unidades. |
| **Item** (`RecipeItem`) | Um insumo da ficha e a quantidade dele. |
| **Produto sem ficha** | Produto ativo que nunca teve ficha, ou cuja ficha está vazia. A venda dele não dá baixa em nada. |
| **Consumo** | Vendido × ficha técnica, somado por insumo. |

## 3. Regras

1. **A quantidade é decimal exata, na unidade de medida do insumo**, com as casas dela, e maior que
   zero. Casa a mais é recusada, como no estoque.
2. **Cada insumo aparece uma vez.** Repetido, não se sabe se é soma ou engano.
3. **Gravar substitui a ficha inteira**, sobre a versão que o editor viu; quem nunca viu ficha grava
   sobre a versão zero. De duas pessoas editando a mesma, vale a primeira; a segunda relê.
4. **Desfazer uma ficha é gravá-la vazia.** O produto volta à lista dos sem ficha.
5. **Produto desativado pode ter ficha:** a venda atrasada dele ainda dá baixa. Só os ativos
   aparecem na lista dos sem ficha.
6. **Insumo em ficha não se apaga.** A recusa diz em quais produtos ele está, inclusive os
   desativados. Tira-se o insumo das fichas antes; se ele também tem lançamento, continua sem poder
   ser apagado ([`stock-ledger.md`](./stock-ledger.md) §3).
7. Produto ou insumo de outro restaurante responde igual ao que não existe.

## 4. Consumo pela venda

- O consumo de um insumo é a soma, em todos os produtos vendidos, de vendido × quantidade da ficha.
- **O cálculo não arredonda.** Prato vendido por quilo pode dar mais casas do que a medida aceita;
  a baixa arredonda o total do dia, uma vez por insumo ([`stock-ledger.md`](./stock-ledger.md) §9).
- Produto vendido sem ficha **fica pendente** e não derruba o dia.
- Vale a ficha de agora: não há histórico de fichas.

## 5. Quem pode

`manage_products`, do restaurante inteiro: **dono e gerente** leem e gravam. RH e funcionário não
têm acesso. O admin da plataforma só entra agindo como dono. O gerente de uma unidade edita a ficha
que vale para todas, como já faz com o produto
([ADR 9.1.0002](../../adr/9_1_0002-manage-products-for-owner-and-manager.md)).
