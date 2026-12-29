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
from restaurant_hub.features.delivery.application.use_cases._day import (
    MAX_OPEN_FROM_PREVIOUS_DAYS,
    day_window,
    is_today,
)
from restaurant_hub.features.delivery.application.use_cases._run_results import run_results
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListRunsUseCase:
    """As saídas abertas no dia, no relógio da unidade, da primeira à última.

    A lista de hoje traz à parte o que ainda está aberto de dias anteriores: a saída das 23h não
    some da tela à meia-noite.
    """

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
        tenant_id, unit_id = query.tenant_id, query.unit_id
        now = self._clock.now()
        day, start, end = day_window(query.day, zone, now)
        found = self._runs.list_created_between(tenant_id, unit_id, start, end)
        earlier, total = (
            self._runs.list_open_created_before(
                tenant_id, unit_id, start, MAX_OPEN_FROM_PREVIOUS_DAYS
            )
            if is_today(day, zone, now)
            else ((), 0)
        )
        return RunDayResult(
            day=day,
            runs=run_results(self._deliveries, tenant_id, unit_id, found),
            open_from_previous_days=run_results(self._deliveries, tenant_id, unit_id, earlier),
            open_from_previous_days_total=total,
        )
