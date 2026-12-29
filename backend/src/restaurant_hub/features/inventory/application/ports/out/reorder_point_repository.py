"""Port de saída: os pontos de reposição dos insumos, por unidade.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-RP1** — `save` grava o ponto, ou substitui o que o endereço já tinha.
- **L-RP2** — `list_by_unit` traz só os da unidade pedida; insumo sem ponto não aparece.
- **L-RP3** — o insumo precisa existir no restaurante; apagado o insumo, o ponto some com ele.
- **L-RP4** — `delete` tira o ponto do endereço, e só dele; sem ponto, não faz nada.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class ReorderPointRepository(Protocol):
    """Persistência de `ReorderPoint`."""

    def save(self, point: ReorderPoint) -> None:
        """Grava ou substitui (L-RP1).

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante (L-RP3).
        """
        ...

    def delete(self, address: StockAddress) -> None:
        """Tira o ponto, se houver (L-RP4)."""
        ...

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ReorderPoint, ...]:
        """Os pontos da unidade (L-RP2), sem ordem prometida."""
        ...
