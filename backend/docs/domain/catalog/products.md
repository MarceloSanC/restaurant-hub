---
title: Domínio catalog/products — os produtos vendidos do restaurante (teoria canônica)
description: Camada teórica do BC catalog — produto, grupo, código no PDV, desativar em vez de apagar, edição concorrente, quem acessa e o que os outros módulos leem
when-use: Consultar antes de mexer no cadastro de produtos e antes das Stages que o consomem (9.5 ficha técnica, 9.6 baixa pela venda, 10.5 importação do PDV, 11.3 cardápio, 11.4 pedido)
keywords: [domain, catalog, produto, grupo, codigo-pdv, desativar, versao, fachada, manage-products]
status: accepted
created_at: 2026-12-28
updated_at: 2026-12-28
bounded_context: catalog
subdomain: products
references:
  - ./menu.md
  - ../identity/tenancy-and-access.md
  - ../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md
  - ../../adr/9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md
  - ../../adr/9_1_0002-manage-products-for-owner-and-manager.md
---

# Domínio catalog/products — os produtos vendidos

## 1. Propósito e limites

O BC `catalog` é o dono do **produto vendido**: o que o restaurante oferece ao cliente. É o ponto
em que estoque, cardápio, pedido e venda do PDV se encontram, e nenhum deles é dono dele
([ADR 0.0.0034](../../adr/0_0_0034-module-map-and-data-ownership-for-steps-9-to-13.md)).

Não é daqui: **insumo e ficha técnica** (`inventory`), **venda e credencial do PDV** (`pos`),
**pedido** (`ordering`). **Preço, ordem e esgotado por unidade** são do `catalog`, no cardápio:
[`menu.md`](./menu.md).

## 2. Língua ubíqua

| Termo | Significado |
|---|---|
| **Produto** (`Product`) | Item que o restaurante vende. É do restaurante, não da unidade: o mesmo prato em duas unidades é um produto só. |
| **Grupo** (`group`) | Rótulo livre para organizar a lista ("Bebidas"). Não é cadastro à parte. |
| **Código no PDV** (`PosCode`) | O código com que o caixa identifica o produto. É por ele que a venda encontra o produto. |
| **Ativo / desativado** | Se o produto está à venda hoje. |
| **Versão** (`version`) | Número da última gravação; quem edita diz qual viu. |

## 3. Regras

1. **Nome** é obrigatório, até 120 caracteres, guardado como foi digitado. **Pode repetir**: quem
   identifica o produto para a venda é o código, e "Suco" em dois grupos é legítimo.
2. **Grupo** é opcional, até 60 caracteres. "Sem grupo" é ausência, nunca texto vazio.
3. **Código no PDV** é opcional, até 60 caracteres, e **único no restaurante quando preenchido**.
   - A comparação é exata: `001` e `1` são códigos diferentes, `a1` e `A1` também.
   - Espaço nas pontas é recusado, não aparado: ele deixaria o produto sem baixa sem que ninguém
     visse por quê.
   - O produto **desativado continua dono do código**: a venda de ontem ainda chega por ele. Para
     reaproveitar o código, tira-se do desativado; daí em diante a venda atrasada casa com o novo.
   - É um código só para o restaurante inteiro, mesmo com mais de uma loja no PDV (premissa, a
     confirmar no piloto).
   - Restaurantes diferentes podem usar o mesmo código.
4. **Produto não se apaga, desativa-se**, e pode voltar
   ([ADR 9.1.0001](../../adr/9_1_0001-products-are-deactivated-never-deleted-and-edited-under-a-version.md)).
   A ficha técnica guarda o id dele em outro módulo, a venda chega pelo código, e o `catalog` não
   tem como saber quem o usa.
5. **Duas pessoas editando o mesmo produto:** vale a primeira; a segunda é recusada e relê. Ninguém
   sobrescreve o que não viu.
6. **A lista** sai por nome, em páginas de 100 (no máximo 200), sem os desativados, a não ser que se
   peça.

## 4. Quem acessa

`manage_products`, do restaurante inteiro: **dono e gerente** leem e editam. RH e funcionário não
têm acesso. O admin da plataforma só entra agindo como dono
([ADR 9.1.0002](../../adr/9_1_0002-manage-products-for-owner-and-manager.md);
[`tenancy-and-access.md`](../identity/tenancy-and-access.md) §3.4). O produto de outro restaurante
responde igual ao que não existe.

## 5. O que os outros módulos leem

Pela fachada de leitura (`application/facade.py`), que não autoriza (quem consome já autorizou). As
leituras de produto trazem também os desativados:

- **por id** — quem guarda o id do produto (a ficha técnica);
- **por código no PDV** — para casar a venda com o produto. Código sem produto não vem na resposta,
  e quem consome o lista como pendente;
- **todos os ativos** — para a lista dos produtos sem ficha técnica (Stage 9.5). Só esta deixa os
  desativados de fora.

O cardápio, que o pedido consome, é outra leitura da mesma fachada ([`menu.md`](./menu.md) §5). O que
a importação do PDV precisar entra com a Stage dela.
