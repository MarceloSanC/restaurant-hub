"""Adapter de saída: `ProductReadPort` sobre a fachada de leitura de catalog.

**A aresta inventory → catalog** (ADR 0.0.0034), na forma da de scheduling sobre staff (ADR
4.4.0004): este pacote é o único de inventory que importa catalog, e só
`catalog.application.facade`, pelo par nomeado no contrato `bc-independence`.
"""

from restaurant_hub.features.catalog.application.facade import CatalogProduct, CatalogReadFacade
from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId, TenantId


def _record(product: CatalogProduct) -> ProductRecord:
    return ProductRecord(
        product_id=ProductId(product.product_id), name=product.name, active=product.active
    )


class LocalProductReadAdapter:
    """O `ProductReadPort` sobre a `CatalogReadFacade`, no mesmo processo."""

    def __init__(self, facade: CatalogReadFacade) -> None:
        self._facade = facade

    def list_products(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[ProductRecord, ...]:
        """L-PD1 e L-PD2."""
        found = self._facade.list_products(tenant_id, frozenset(str(raw) for raw in product_ids))
        return tuple(_record(product) for product in found)

    def list_active_products(self, tenant_id: TenantId) -> tuple[ProductRecord, ...]:
        """L-PD3."""
        return tuple(_record(p) for p in self._facade.list_active_products(tenant_id))
