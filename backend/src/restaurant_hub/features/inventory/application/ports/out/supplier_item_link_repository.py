"""Port de saída: o que cada unidade decidiu sobre os itens de fornecedor (ligação ou marca).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SL1** — `save` grava a ligação e `save_mark`, a marca de "não é estoque"; cada uma substitui o
  que a unidade já tinha para o mesmo item, fosse ligação ou marca. Nunca há as duas.
- **L-SL2** — `list_by_supplier` traz só as da unidade e do fornecedor pedidos.
- **L-SL3** — o insumo precisa existir no restaurante; apagado o insumo, a ligação some com ele, e
  o item volta a ficar pendente. A marca não depende de insumo nenhum.
- **L-SL4** — `save_mark` com `marked=False` apaga a marca, e só ela: a ligação do mesmo item fica.
  Sem marca, nada muda.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
    SupplierItemDecision,
    SupplierItemLink,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class SupplierItemLinkRepository(Protocol):
    """Persistência de `SupplierItemDecision`."""

    def save(self, link: SupplierItemLink) -> None:
        """Grava ou substitui (L-SL1).

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante (L-SL3).
        """
        ...

    def save_mark(self, mark: NotStockItem, *, marked: bool) -> None:
        """Grava a marca (L-SL1), ou a desfaz: o item volta a ficar pendente (L-SL4)."""
        ...

    def list_by_supplier(
        self, tenant_id: TenantId, unit_id: UnitId, supplier_tax_id: str
    ) -> tuple[SupplierItemDecision, ...]:
        """As decisões da unidade para um fornecedor (L-SL2), sem ordem prometida."""
        ...
