"""Use case: listar os produtos do restaurante, uma página por vez."""

from restaurant_hub.features.catalog.application.dtos.queries import ListProductsQuery
from restaurant_hub.features.catalog.application.dtos.results import (
    ProductPageResult,
    to_product_result,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)


class ListProductsUseCase:
    """Lista por nome; os desativados só vêm quando pedidos."""

    def __init__(self, products: ProductRepository, guard: AccessGuard) -> None:
        self._products = products
        self._guard = guard

    def execute(self, query: ListProductsQuery) -> ProductPageResult:
        """A página pedida. Lê um produto a mais para dizer se há outra, sem contar tudo."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=query.tenant_id
        )
        found = self._products.list_by_tenant(
            query.tenant_id,
            include_inactive=query.include_inactive,
            limit=query.limit + 1,
            offset=query.offset,
        )
        return ProductPageResult(
            products=tuple(to_product_result(product) for product in found[: query.limit]),
            has_more=len(found) > query.limit,
        )
