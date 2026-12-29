"""Port de saída: os restaurantes da plataforma, que são de identity.

Billing precisa do nome, para o admin saber de quem é a assinatura, e de **quantas unidades** o
restaurante tem, porque o preço é por unidade.

**As leis:**

- **L-RD1 — só leitura**, e a falha da fonte sobe como é.
- **L-RD2 — a lista traz todos**, por nome e, no empate, por id.
- **L-RD3 — restaurante desconhecido é `None`**, não erro.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


@dataclass(frozen=True)
class RestaurantEntry:
    """Um restaurante da plataforma."""

    tenant_id: TenantId
    name: str
    unit_count: int


class RestaurantDirectory(Protocol):
    """Os restaurantes que têm, ou teriam, assinatura."""

    def find_restaurant(self, tenant_id: TenantId) -> RestaurantEntry | None:
        """O restaurante, ou `None` (L-RD3)."""
        ...

    def list_restaurants(self) -> tuple[RestaurantEntry, ...]:
        """Todos os restaurantes (L-RD2)."""
        ...
