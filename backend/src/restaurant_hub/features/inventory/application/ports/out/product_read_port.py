"""Port de saída: os produtos vendidos, que são de catalog, no vocabulário de inventory.

O implementador é `adapters/out/catalog/local_product_read_adapter.py`, sobre a
`CatalogReadFacade` (ADR 0.0.0034). Só lê, e não autoriza: o use case já autorizou.

- **L-PD1** — toda leitura é do restaurante pedido; produto alheio ou inexistente é omitido.
- **L-PD2** — `list_products` traz também os desativados: a venda atrasada ainda dá baixa.
- **L-PD3** — `list_active_products` traz **todos** os ativos, por nome.
- **L-PD4** — `find_by_pos_codes` casa o código do PDV por igualdade exata, com os desativados; o
  código sem produto fica fora do mapa.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId, TenantId


@dataclass(frozen=True)
class ProductRecord:
    """O que inventory precisa saber de um produto."""

    product_id: ProductId
    name: str
    active: bool


class ProductReadPort(Protocol):
    """Leitura dos produtos do restaurante."""

    def list_products(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[ProductRecord, ...]:
        """Os produtos pedidos que são do restaurante, ativos ou não (L-PD1, L-PD2)."""
        ...

    def list_active_products(self, tenant_id: TenantId) -> tuple[ProductRecord, ...]:
        """Todos os produtos ativos do restaurante (L-PD3)."""
        ...

    def find_by_pos_codes(
        self, tenant_id: TenantId, pos_codes: frozenset[str]
    ) -> Mapping[str, ProductRecord]:
        """O produto que hoje tem cada código (L-PD4)."""
        ...
