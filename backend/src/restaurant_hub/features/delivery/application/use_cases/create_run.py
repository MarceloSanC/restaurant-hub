"""Use case: abrir uma saída com as entregas escolhidas (ADR 12.3.0001)."""

from restaurant_hub.features.delivery.application.dtos.commands import CreateRunCommand
from restaurant_hub.features.delivery.application.dtos.results import RunResult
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
    existing_courier,
    planned_deliveries,
)
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import RunId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateRunUseCase:
    """Cria a saída em montagem; a entrega não entregue volta a pendente para a nova tentativa."""

    def __init__(  # noqa: PLR0913 — três repositórios, relógio, ids e guard
        self,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        couriers: CourierRepository,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._couriers = couriers
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: CreateRunCommand) -> RunResult:
        """Grava a saída e as entregas, e devolve a saída.

        Raises:
            CourierNotFoundError, DeliveryNotFoundError: não existe na unidade.
            InactiveCourierError: o entregador está desativado.
            InvalidRunStopsError: entrega repetida ou paradas demais.
            InvalidDeliveryTransitionError: alguma está em rota ou já foi entregue.
            DeliveryInOpenRunError: alguma já está em outra saída aberta.
            DeliveryVersionConflictError: alguma não está na versão que a pessoa viu.
            CustomerDataErasedError: o dado do cliente de alguma já foi apagado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id = command.tenant_id, command.unit_id
        run = DeliveryRun.plan(
            RunId(str(self._ids.next_id())),
            existing_courier(self._couriers, tenant_id, unit_id, command.courier_id),
            [stop.delivery_id for stop in command.stops],
            self._clock.now(),
        )
        found = planned_deliveries(self._deliveries, tenant_id, unit_id, command.stops)
        self._runs.add(run, [delivery.include_in_run() for delivery in found.values()])
        return run_result(self._deliveries, run)
