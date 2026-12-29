"""Use case: os pedidos do atendimento atual, para o cliente na mesa (Stage 11.4)."""

from decimal import Decimal

from restaurant_hub.features.ordering.application.dtos.queries import GetCustomerOrdersQuery
from restaurant_hub.features.ordering.application.dtos.results import (
    CustomerOrdersResult,
    to_customer_order_result,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.application.use_cases._table_access import TableAccess


class GetCustomerOrdersUseCase:
    """Só o atendimento aberto agora: encerrada a conta, os pedidos dela somem daqui."""

    def __init__(
        self, access: TableAccess, services: TableServiceRepository, orders: OrderRepository
    ) -> None:
        self._access = access
        self._services = services
        self._orders = orders

    def execute(self, query: GetCustomerOrdersQuery) -> CustomerOrdersResult:
        """Os pedidos, inclusive os lançados pelo atendente, e o total sem os cancelados.

        Raises:
            TooManyRequestsError, TableNotAvailableError: como em `TableAccess.admit`.
        """
        # O código da mesa antes de tudo (ADR 11.4.0001).
        table = self._access.admit(query.credential)
        service = self._services.find_open_by_table(table.tenant_id, table.unit_id, table.id)
        orders = (
            ()
            if service is None
            else self._orders.list_by_service(table.tenant_id, table.unit_id, service.id)
        )
        return CustomerOrdersResult(
            table_name=table.name,
            visit_id=None if service is None else service.id,
            orders=tuple(to_customer_order_result(order) for order in orders),
            total=sum((order.amount_due for order in orders), Decimal("0.00")),
        )
