"""Use case: desistir de uma saída que não saiu."""

from restaurant_hub.features.delivery.application.dtos.commands import CancelRunCommand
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
from restaurant_hub.features.delivery.application.use_cases._records import run_at_version
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result
from restaurant_hub.shared.application.ports.out.clock import Clock


class CancelRunUseCase:
    """Em montagem → cancelada; as entregas ficam pendentes e livres para outra saída."""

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

    def execute(self, command: CancelRunCommand) -> RunResult:
        """Grava a mudança e devolve a saída na versão nova.

        Raises:
            RunNotFoundError: não existe na unidade.
            RunVersionConflictError: outra mudança entrou antes.
            InvalidRunStatusError: a saída não está em montagem.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        run = run_at_version(
            self._runs,
            command.tenant_id,
            command.unit_id,
            command.run_id,
            command.expected_version,
        )
        cancelled = run.cancel(self._clock.now())
        self._runs.update(cancelled, ())
        return run_result(self._deliveries, cancelled)
