"""Use case: a fila da cozinha de uma unidade (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.queries import ListKitchenQueueQuery
from restaurant_hub.features.ordering.application.dtos.results import (
    QueuedOrderResult,
    to_order_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository


class ListKitchenQueueUseCase:
    """Os pedidos por entregar, do mais antigo para o mais novo, com o nome da mesa."""

    def __init__(
        self,
        orders: OrderRepository,
        tables: DiningTableRepository,
        guard: AccessGuard,
    ) -> None:
        self._orders = orders
        self._tables = tables
        self._guard = guard

    def execute(self, query: ListKitchenQueueQuery) -> tuple[QueuedOrderResult, ...]:
        """A fila inteira: ela só cresce até a cozinha entregar ou cancelar."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        orders = self._orders.list_pending(query.tenant_id, query.unit_id)
        # As mesas depois dos pedidos: mesa não se apaga, então a de todo pedido lido está aqui.
        names = {
            table.id: table.name
            for table in self._tables.list_by_unit(query.tenant_id, query.unit_id)
        }
        return tuple(
            QueuedOrderResult(names[order.table_id], to_order_result(order)) for order in orders
        )
