"""Adapter de saída: `SalesReadPort` sobre a fachada de leitura de pos.

**A aresta inventory → pos** (ADR 0.0.0034), na forma da de catalog: este pacote é o único de
inventory que importa pos, e só `pos.application.facade`, pelo par nomeado no contrato
`bc-independence`.
"""

from datetime import date

from restaurant_hub.features.inventory.application.ports.out.sales_read_port import (
    SalesDay,
    SoldProduct,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.application.facade import SalesReadFacade


class LocalSalesReadAdapter:
    """O `SalesReadPort` sobre a `SalesReadFacade`, no mesmo processo."""

    def __init__(self, facade: SalesReadFacade) -> None:
        self._facade = facade

    def find_sales_day(self, tenant_id: TenantId, unit_id: UnitId, day: date) -> SalesDay | None:
        """L-SR1 e L-SR2. O valor vendido fica em pos: a baixa não o usa."""
        sales = self._facade.find_day(tenant_id, unit_id, day)
        if sales is None:
            return None
        return SalesDay(
            imported_at=sales.imported_at,
            products=tuple(
                SoldProduct(item.product_code, item.product_name, item.quantity)
                for item in sales.products
            ),
        )
