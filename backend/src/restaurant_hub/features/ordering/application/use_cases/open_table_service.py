"""Use case: abrir o atendimento de uma mesa (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import OpenTableServiceCommand
from restaurant_hub.features.ordering.application.dtos.results import (
    TableServiceResult,
    to_service_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TableServiceId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class OpenTableServiceUseCase:
    """Abre a mesa; a partir daqui ela recebe pedido."""

    def __init__(
        self,
        services: TableServiceRepository,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._services = services
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: OpenTableServiceCommand) -> TableServiceResult:
        """Abre e devolve o atendimento.

        Raises:
            DiningTableNotFoundError: a unidade não tem esta mesa.
            InactiveTableError: a mesa está desativada.
            TableAlreadyOpenError: a mesa já tem atendimento aberto.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        service_id = TableServiceId(str(self._ids.next_id()))
        now = self._clock.now()
        service = self._services.open(
            command.tenant_id,
            command.unit_id,
            command.table_id,
            lambda table: table.open_service(service_id, by=scope.user_id, at=now),
        )
        return to_service_result(service)
