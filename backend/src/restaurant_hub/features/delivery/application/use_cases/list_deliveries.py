"""Use case: listar as entregas de um dia da unidade (ADR 12.2.0001)."""

from restaurant_hub.features.delivery.application.dtos.queries import ListDeliveriesQuery
from restaurant_hub.features.delivery.application.dtos.results import (
    DeliveryDayResult,
    to_delivery_result,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.delivery.application.use_cases._day import (
    MAX_OPEN_FROM_PREVIOUS_DAYS,
    day_window,
    is_today,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListDeliveriesUseCase:
    """As entregas digitadas no dia, no relógio da unidade, da primeira à última.

    A lista de hoje traz à parte as de dias anteriores que ainda não terminaram.
    """

    def __init__(
        self,
        deliveries: DeliveryRepository,
        timezones: UnitTimezoneReader,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._deliveries = deliveries
        self._timezones = timezones
        self._clock = clock
        self._guard = guard

    def execute(self, query: ListDeliveriesQuery) -> DeliveryDayResult:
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
        found = self._deliveries.list_created_between(tenant_id, unit_id, start, end)
        earlier, total = (
            self._deliveries.list_open_created_before(
                tenant_id, unit_id, start, MAX_OPEN_FROM_PREVIOUS_DAYS
            )
            if is_today(day, zone, now)
            else ((), 0)
        )
        return DeliveryDayResult(
            day=day,
            deliveries=tuple(to_delivery_result(delivery) for delivery in found),
            open_from_previous_days=tuple(to_delivery_result(delivery) for delivery in earlier),
            open_from_previous_days_total=total,
        )
