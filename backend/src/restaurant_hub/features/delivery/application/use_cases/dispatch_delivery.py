"""Use case: pôr uma entrega em rota com um entregador."""

from restaurant_hub.features.delivery.application.dtos.commands import DispatchDeliveryCommand
from restaurant_hub.features.delivery.application.dtos.results import (
    DeliveryResult,
    to_delivery_result,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import (
    delivery_at_version,
    existing_courier,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class DispatchDeliveryUseCase:
    """Pendente → em rota."""

    def __init__(
        self,
        deliveries: DeliveryRepository,
        couriers: CourierRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._deliveries = deliveries
        self._couriers = couriers
        self._clock = clock
        self._guard = guard

    def execute(self, command: DispatchDeliveryCommand) -> DeliveryResult:
        """Grava a mudança e devolve a entrega na versão nova.

        Raises:
            DeliveryNotFoundError: não existe na unidade.
            DeliveryVersionConflictError: outra mudança entrou antes.
            CourierNotFoundError: o entregador não existe na unidade.
            InvalidDeliveryTransitionError: a entrega não está pendente.
            InactiveCourierError: o entregador está desativado.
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
        courier = existing_courier(
            self._couriers, command.tenant_id, command.unit_id, command.courier_id
        )
        changed = delivery.dispatch(courier, self._clock.now())
        self._deliveries.update(changed)
        return to_delivery_result(changed)
