"""Use case: ler um atendimento, com os pedidos e a conta (Stage 11.1)."""

from decimal import Decimal

from restaurant_hub.features.ordering.application.dtos.queries import GetTableServiceQuery
from restaurant_hub.features.ordering.application.dtos.results import (
    TableServiceDetailResult,
    to_service_result,
)
from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.author_names import AuthorNames
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.application.use_cases._author_names import named_orders


class GetTableServiceUseCase:
    """O atendimento, aberto ou encerrado; pedido cancelado aparece e não soma."""

    def __init__(
        self,
        services: TableServiceRepository,
        tables: DiningTableRepository,
        orders: OrderRepository,
        authors: AuthorNames,
        guard: AccessGuard,
    ) -> None:
        self._services = services
        self._tables = tables
        self._orders = orders
        self._authors = authors
        self._guard = guard

    def execute(self, query: GetTableServiceQuery) -> TableServiceDetailResult:
        """O atendimento e a conta dele.

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        service = self._services.find_by_id(query.tenant_id, query.unit_id, query.service_id)
        if service is None:
            raise TableServiceNotFoundError(query.service_id)
        table = self._tables.find_by_id(query.tenant_id, query.unit_id, service.table_id)
        if table is None:  # mesa não se apaga: só um dado corrompido chega aqui
            raise DiningTableNotFoundError(service.table_id)
        orders = self._orders.list_by_service(query.tenant_id, query.unit_id, service.id)
        return TableServiceDetailResult(
            service=to_service_result(service),
            table_name=table.name,
            orders=named_orders(query.tenant_id, orders, self._authors),
            total=sum((order.amount_due for order in orders), Decimal("0.00")),
        )
