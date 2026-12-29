"""Port de saída: o cardápio de uma unidade, como o cliente o vê.

O pedido **copia** daqui o nome e o preço (ADR 0.0.0034 §4), então o cardápio é lido na hora de
pedir, e nunca para ler um pedido já feito. O que quem pede manda é só o id do produto.

- **L-MN1** — só o que está à venda na unidade e no restaurante pedidos, na ordem de exibição; o
  esgotado vem marcado. Produto fora do cardápio, desativado ou alheio é ausência.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class MenuProduct:
    """Um produto à venda; quem valida nome e preço para o pedido é o domínio."""

    product_id: ProductId
    name: str
    description: str | None
    price: Decimal
    sold_out: bool


@dataclass(frozen=True)
class MenuGroup:
    """Um grupo do cardápio; `name` é `None` para os produtos sem grupo."""

    name: str | None
    products: tuple[MenuProduct, ...]


class Menu(Protocol):
    """O cardápio de uma unidade, no instante da consulta."""

    def read(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuGroup, ...]:
        """Os grupos do cardápio (L-MN1)."""
        ...
