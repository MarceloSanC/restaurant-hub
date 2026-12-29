"""Use case: ler uma saída da unidade."""

from restaurant_hub.features.delivery.application.dtos.queries import GetRunQuery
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
from restaurant_hub.features.delivery.application.use_cases._records import existing_run
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result


class GetRunUseCase:
    """A saída, com as paradas na ordem."""

    def __init__(
        self, runs: DeliveryRunRepository, deliveries: DeliveryRepository, guard: AccessGuard
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._guard = guard

    def execute(self, query: GetRunQuery) -> RunResult:
        """A saída da unidade.

        Raises:
            RunNotFoundError: não existe na unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        run = existing_run(self._runs, query.tenant_id, query.unit_id, query.run_id)
        return run_result(self._deliveries, run)
