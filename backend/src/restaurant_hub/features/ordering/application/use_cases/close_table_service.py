"""Use case: encerrar o atendimento de uma mesa (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import CloseTableServiceCommand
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
from restaurant_hub.shared.application.ports.out.clock import Clock


class CloseTableServiceUseCase:
    """Encerra na conta; com pedido por entregar, recusa."""

    def __init__(
        self,
        services: TableServiceRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._services = services
        self._clock = clock
        self._guard = guard

    def execute(self, command: CloseTableServiceCommand) -> TableServiceResult:
        """Encerra e devolve o atendimento.

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
            TableServiceClosedError: já estava encerrado.
            PendingOrdersError: há pedido por entregar.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        now = self._clock.now()
        service = self._services.close(
            command.tenant_id,
            command.unit_id,
            command.service_id,
            lambda current, pending: current.close(
                by=scope.user_id, at=now, pending_orders=pending
            ),
        )
        return to_service_result(service)
