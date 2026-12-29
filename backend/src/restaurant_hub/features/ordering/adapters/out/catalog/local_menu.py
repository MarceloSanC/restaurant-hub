"""Adapter de saída: o `Menu` sobre a fachada de leitura de catalog.

**A aresta ordering → catalog** (ADR 0.0.0034): este pacote é o único de ordering que importa
catalog, e só `catalog.application.facade`, pelo par nomeado no contrato `bc-independence`.
"""

from restaurant_hub.features.catalog.application.facade import (
    CatalogMenuGroup,
    CatalogMenuProduct,
    CatalogReadFacade,
)
from restaurant_hub.features.ordering.application.ports.out.menu import MenuGroup, MenuProduct
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


def _product(product: CatalogMenuProduct) -> MenuProduct:
    return MenuProduct(
        product_id=ProductId(product.product_id),
        name=product.name,
        description=product.description,
        price=product.price,
        sold_out=product.sold_out,
    )


def _group(group: CatalogMenuGroup) -> MenuGroup:
    return MenuGroup(name=group.name, products=tuple(_product(p) for p in group.products))


class LocalMenu:
    """O `Menu` sobre a `CatalogReadFacade`, no mesmo processo."""

    def __init__(self, facade: CatalogReadFacade) -> None:
        self._facade = facade

    def read(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuGroup, ...]:
        """L-MN1."""
        return tuple(_group(group) for group in self._facade.read_unit_menu(tenant_id, unit_id))
