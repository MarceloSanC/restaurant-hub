"""O produto da ficha tem de ser do restaurante — a mesma conferência de ler e de gravar."""

from restaurant_hub.features.inventory.application.errors import ProductNotFoundError
from restaurant_hub.features.inventory.application.ports.out.product_read_port import (
    ProductReadPort,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId, TenantId


def ensure_product_exists(
    products: ProductReadPort, tenant_id: TenantId, product_id: ProductId
) -> None:
    """Passa se o produto é do restaurante, ativo ou não.

    Raises:
        ProductNotFoundError: não existe no restaurante; o de outro recebe a mesma resposta.
    """
    if not products.list_products(tenant_id, frozenset({product_id})):
        raise ProductNotFoundError(product_id)
