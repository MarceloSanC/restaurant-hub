"""Use case: o cardápio, para o cliente na mesa (Stage 11.4)."""

from restaurant_hub.features.ordering.application.dtos.queries import GetCustomerMenuQuery
from restaurant_hub.features.ordering.application.dtos.results import CustomerMenuResult
from restaurant_hub.features.ordering.application.ports.out.menu import Menu
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.application.use_cases._table_access import TableAccess


class GetCustomerMenuUseCase:
    """O cardápio da unidade da mesa; aparece também antes de a equipe abrir a mesa."""

    def __init__(self, access: TableAccess, services: TableServiceRepository, menu: Menu) -> None:
        self._access = access
        self._services = services
        self._menu = menu

    def execute(self, query: GetCustomerMenuQuery) -> CustomerMenuResult:
        """O cardápio e o atendimento em que se pode pedir, se há um.

        Raises:
            TooManyRequestsError, TableNotAvailableError: como em `TableAccess.admit`.
        """
        # O código da mesa antes de tudo (ADR 11.4.0001).
        table = self._access.admit(query.credential)
        service = self._services.find_open_by_table(table.tenant_id, table.unit_id, table.id)
        return CustomerMenuResult(
            table_name=table.name,
            visit_id=None if service is None else service.id,
            groups=self._menu.read(table.tenant_id, table.unit_id),
        )
