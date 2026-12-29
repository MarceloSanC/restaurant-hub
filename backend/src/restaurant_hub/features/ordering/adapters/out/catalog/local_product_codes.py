"""Adapter de saída: o `ProductCodes` sobre a fachada de leitura de catalog (Stage 11.5)."""

from collections.abc import Mapping

from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.ordering.domain.value_objects.identifiers import ProductId, TenantId


class LocalProductCodes:
    """O `ProductCodes` sobre a `CatalogReadFacade`, no mesmo processo."""

    def __init__(self, facade: CatalogReadFacade) -> None:
        self._facade = facade

    def read(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> Mapping[ProductId, str]:
        """O código de cada produto que tem um, ativo ou não."""
        products = self._facade.list_products(tenant_id, frozenset(product_ids))
        return {
            ProductId(product.product_id): product.pos_code
            for product in products
            if product.pos_code is not None
        }
