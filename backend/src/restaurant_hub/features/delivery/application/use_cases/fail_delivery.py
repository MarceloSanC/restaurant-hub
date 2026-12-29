"""Use case: marcar uma entrega como não entregue."""

from restaurant_hub.features.delivery.application.dtos.commands import FailDeliveryCommand
from restaurant_hub.features.delivery.application.dtos.results import (
    DeliveryResult,
    to_delivery_result,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import delivery_at_version
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from restaurant_hub.shared.application.ports.out.clock import Clock


class FailDeliveryUseCase:
    """Pendente ou em rota → não entregue, com o motivo."""

    def __init__(
        self,
        deliveries: DeliveryRepository,
        runs: DeliveryRunRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._deliveries = deliveries
        self._runs = runs
        self._clock = clock
        self._guard = guard

    def execute(self, command: FailDeliveryCommand) -> DeliveryResult:
        """Grava a mudança, também na saída que leva a entrega, e devolve a entrega.

        Raises:
            DeliveryNotFoundError: não existe na unidade.
            DeliveryVersionConflictError: outra mudança entrou antes.
            InvalidDeliveryTransitionError: a entrega já foi encerrada.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        delivery = delivery_at_version(
            self._deliveries,
            command.tenant_id,
            command.unit_id,
            command.delivery_id,
            command.expected_version,
        )
        changed = delivery.fail(command.reason, self._clock.now())
        self._runs.close_delivery(changed, lambda run: run.record(changed, SettledBy.TEAM))
        return to_delivery_result(changed)
