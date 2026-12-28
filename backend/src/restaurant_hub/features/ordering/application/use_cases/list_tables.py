"""Use case: as mesas da unidade e quais estão ocupadas (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.queries import ListTablesQuery
from restaurant_hub.features.ordering.application.dtos.results import (
    TableOverviewResult,
    to_service_result,
    to_table_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)


class ListTablesUseCase:
    """Todas as mesas, inclusive as desativadas, com o atendimento aberto de cada uma."""

    def __init__(
        self,
        tables: DiningTableRepository,
        services: TableServiceRepository,
        guard: AccessGuard,
    ) -> None:
        self._tables = tables
        self._services = services
        self._guard = guard

    def execute(self, query: ListTablesQuery) -> tuple[TableOverviewResult, ...]:
        """As mesas por nome."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        tables = self._tables.list_by_unit(query.tenant_id, query.unit_id)
        open_by_table = {
            service.table_id: to_service_result(service)
            for service in self._services.list_open(query.tenant_id, query.unit_id)
        }
        return tuple(
            TableOverviewResult(to_table_result(table), open_by_table.get(table.id))
            for table in tables
        )
