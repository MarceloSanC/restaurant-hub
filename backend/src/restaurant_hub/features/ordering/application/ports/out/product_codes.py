"""Port de saída: o código de cada produto no PDV (Stage 11.5).

O cardápio não o traz, porque o cliente final lê o cardápio. Lê-se na hora de enviar e de mostrar
à equipe, e não na do pedido: o código corrigido vale para o que ainda não foi.
"""

from collections.abc import Mapping
from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import ProductId, TenantId


class ProductCodes(Protocol):
    """Os códigos no PDV dos produtos do restaurante."""

    def read(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> Mapping[ProductId, str]:
        """O código de cada produto que tem um; o que não tem, ou não existe, fica de fora."""
        ...
