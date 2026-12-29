"""Use case: listar as entregas de um dia da unidade (ADR 12.2.0001)."""

from restaurant_hub.features.delivery.application.dtos.queries import ListDeliveriesQuery
from restaurant_hub.features.delivery.application.dtos.results import (
    DeliveryDayResult,
    to_delivery_result,
)
from restaurant_hub.features.delivery.application.errors import InvalidDeliveryDayError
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
from restaurant_hub.features.delivery.domain.services.unit_day import day_bounds, day_of
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListDeliveriesUseCase:
    """As entregas digitadas no dia, no relógio da unidade, da primeira à última."""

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
        day = query.day if query.day is not None else day_of(self._clock.now(), zone)
        try:
            start, end = day_bounds(day, zone)
        except OverflowError as error:
            raise InvalidDeliveryDayError from error
        found = self._deliveries.list_created_between(query.tenant_id, query.unit_id, start, end)
        return DeliveryDayResult(
            day=day, deliveries=tuple(to_delivery_result(delivery) for delivery in found)
        )
