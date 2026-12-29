"""Use case: listar as saídas de um dia da unidade."""

from restaurant_hub.features.delivery.application.dtos.queries import ListRunsQuery
from restaurant_hub.features.delivery.application.dtos.results import RunDayResult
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
from restaurant_hub.features.delivery.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.delivery.application.use_cases._day import day_window
from restaurant_hub.features.delivery.application.use_cases._run_results import run_results
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListRunsUseCase:
    """As saídas abertas no dia, no relógio da unidade, da primeira à última."""

    def __init__(
        self,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        timezones: UnitTimezoneReader,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._timezones = timezones
        self._clock = clock
        self._guard = guard

    def execute(self, query: ListRunsQuery) -> RunDayResult:
        """O dia pedido, ou hoje; a resposta diz qual foi.

        Raises:
            UnitTimezoneUnavailableError: a unidade não tem fuso utilizável.
            InvalidDeliveryDayError: dia na ponta do calendário.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        zone = self._timezones.timezone_of(query.tenant_id, query.unit_id)
        day, start, end = day_window(query.day, zone, self._clock.now())
        found = self._runs.list_created_between(query.tenant_id, query.unit_id, start, end)
        return RunDayResult(
            day=day,
            runs=run_results(self._deliveries, query.tenant_id, query.unit_id, found),
        )
