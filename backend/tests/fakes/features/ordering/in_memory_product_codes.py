"""Fake de `ProductCodes`: o código de cada produto no PDV."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.ordering.application.ports.out.product_codes import ProductCodes
from restaurant_hub.features.ordering.domain.value_objects.identifiers import ProductId, TenantId


@dataclass
class InMemoryProductCodes:
    """Os códigos por produto."""

    codes: dict[str, str] = field(default_factory=dict)

    def read(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> Mapping[ProductId, str]:
        return {id_: self.codes[id_] for id_ in product_ids if id_ in self.codes}


_conforms: ProductCodes = InMemoryProductCodes()
