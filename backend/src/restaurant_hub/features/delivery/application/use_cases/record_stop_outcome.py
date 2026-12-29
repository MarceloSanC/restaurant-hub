"""Use case: marcar o desfecho de uma parada da saída (ADR 12.3.0001).

**Só a autorização é de quem tem login.** O link do entregador (Stage 12.4) autoriza a saída, e não
a unidade, e chama a mesma `settle_stop`.
"""

from restaurant_hub.features.delivery.application.dtos.commands import RecordStopOutcomeCommand
from restaurant_hub.features.delivery.application.dtos.results import RunResult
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
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result
from restaurant_hub.features.delivery.application.use_cases._stop_outcome import settle_stop
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from restaurant_hub.shared.application.ports.out.clock import Clock


class RecordStopOutcomeUseCase:
    """Entregue, ou não entregue com o motivo; o último desfecho encerra a saída."""

    def __init__(
        self,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._clock = clock
        self._guard = guard

    def execute(self, command: RecordStopOutcomeCommand) -> RunResult:
        """Grava a entrega e a saída, e devolve a saída.

        Raises:
            RunNotFoundError: a saída não existe na unidade.
            DeliveryNotInRunError: a entrega não é parada dela.
            StopAlreadySettledError: a parada já tem desfecho.
            InvalidRunStatusError: a saída não está em rota.
            DeliveryVersionConflictError: a entrega mudou durante o pedido.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        run = settle_stop(
            self._runs,
            self._deliveries,
            command.tenant_id,
            command.unit_id,
            command.run_id,
            command.delivery_id,
            command.reason,
            SettledBy.TEAM,
            self._clock.now(),
        )
        return run_result(self._deliveries, run)
