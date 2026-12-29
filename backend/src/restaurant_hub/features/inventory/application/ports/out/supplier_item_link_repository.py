"""Port de saída: as ligações entre item de fornecedor e insumo, por unidade.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-SL1** — `save` grava a ligação, ou substitui a que a unidade já tinha para o mesmo item.
- **L-SL2** — `list_by_supplier` traz só as da unidade e do fornecedor pedidos.
- **L-SL3** — o insumo precisa existir no restaurante; apagado o insumo, a ligação some com ele, e
  o item volta a ficar pendente.
"""

from typing import Protocol

from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class SupplierItemLinkRepository(Protocol):
    """Persistência de `SupplierItemLink`."""

    def save(self, link: SupplierItemLink) -> None:
        """Grava ou substitui (L-SL1).

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante (L-SL3).
        """
        ...

    def list_by_supplier(
        self, tenant_id: TenantId, unit_id: UnitId, supplier_tax_id: str
    ) -> tuple[SupplierItemLink, ...]:
        """As ligações da unidade para um fornecedor (L-SL2), sem ordem prometida."""
        ...
