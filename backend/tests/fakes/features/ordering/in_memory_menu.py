"""Fake de `Menu`: o que cada unidade vende, num grupo só."""

import dataclasses
from decimal import Decimal

from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuGroup,
    MenuProduct,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


class InMemoryMenu:
    """O cardápio em memória, por unidade e produto."""

    def __init__(self) -> None:
        self._on_sale: dict[tuple[str, str], dict[str, MenuProduct]] = {}

    def sell(  # noqa: PLR0913 — a unidade (2) e o produto
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        product_id: str,
        name: str,
        price: str,
        *,
        sold_out: bool = False,
    ) -> None:
        """Põe o produto à venda, ou troca o que já está."""
        product = MenuProduct(ProductId(product_id), name, None, Decimal(price), sold_out)
        self._on_sale.setdefault((tenant_id, unit_id), {})[product_id] = product

    def sell_out(self, tenant_id: TenantId, unit_id: UnitId, product_id: str) -> None:
        """Marca o produto como esgotado."""
        products = self._on_sale[tenant_id, unit_id]
        products[product_id] = dataclasses.replace(products[product_id], sold_out=True)

    def read(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuGroup, ...]:
        products = tuple(self._on_sale.get((tenant_id, unit_id), {}).values())
        return (MenuGroup("Pratos", products),) if products else ()


_conforms: Menu = InMemoryMenu()
