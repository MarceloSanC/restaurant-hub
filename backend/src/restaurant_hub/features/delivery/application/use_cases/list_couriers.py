"""Use case: listar os entregadores da unidade."""

from restaurant_hub.features.delivery.application.dtos.queries import ListCouriersQuery
from restaurant_hub.features.delivery.application.dtos.results import (
    CourierResult,
    to_courier_result,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)


class ListCouriersUseCase:
    """Lista por nome; os desativados só quando pedidos."""

    def __init__(self, couriers: CourierRepository, guard: AccessGuard) -> None:
        self._couriers = couriers
        self._guard = guard

    def execute(self, query: ListCouriersQuery) -> tuple[CourierResult, ...]:
        """Os entregadores da unidade."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        found = self._couriers.list_by_unit(
            query.tenant_id, query.unit_id, include_inactive=query.include_inactive
        )
        return tuple(to_courier_result(courier) for courier in found)
