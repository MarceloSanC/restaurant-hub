"""Use case: pôr uma entrega em rota com um entregador: uma saída de uma parada só."""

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
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import (
    delivery_at_version,
    existing_courier,
)
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import RunId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class DispatchDeliveryUseCase:
    """Pendente → em rota, com a saída que a leva (ADR 12.3.0001)."""

    def __init__(  # noqa: PLR0913 — três repositórios, relógio, ids e guard
        self,
        deliveries: DeliveryRepository,
        couriers: CourierRepository,
        runs: DeliveryRunRepository,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._deliveries = deliveries
        self._couriers = couriers
        self._runs = runs
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: DispatchDeliveryCommand) -> DeliveryResult:
        """Grava a mudança e devolve a entrega na versão nova.

        Raises:
            DeliveryNotFoundError: não existe na unidade.
            DeliveryVersionConflictError: outra mudança entrou antes.
            CourierNotFoundError: o entregador não existe na unidade.
            InvalidDeliveryTransitionError: a entrega não está pendente.
            CustomerDataErasedError: o dado do cliente já foi apagado.
            InactiveCourierError: o entregador está desativado.
            DeliveryInOpenRunError: a entrega já está numa saída em montagem.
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
        now = self._clock.now()
        changed = delivery.dispatch(courier, now)
        run_id = RunId(str(self._ids.next_id()))
        run = DeliveryRun.plan(run_id, courier, (delivery.id,), now).depart(courier, now)
        self._runs.add(run, (changed,))
        return to_delivery_result(changed)
