"""Use case: reordenar, incluir e retirar paradas de uma saída em montagem."""

from restaurant_hub.features.delivery.application.dtos.commands import UpdateRunCommand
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
    run_at_version,
)
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result


class UpdateRunUseCase:
    """Substitui o entregador e a lista de paradas; a entrega retirada continua pendente."""

    def __init__(
        self,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        couriers: CourierRepository,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._couriers = couriers
        self._guard = guard

    def execute(self, command: UpdateRunCommand) -> RunResult:
        """Grava a mudança e devolve a saída na versão nova.

        Raises:
            RunNotFoundError, CourierNotFoundError, DeliveryNotFoundError: não existe na unidade.
            RunVersionConflictError: outra mudança entrou antes.
            InvalidRunStatusError: a saída não está mais em montagem.
            InactiveCourierError: o entregador está desativado.
            InvalidRunStopsError: entrega repetida ou paradas demais.
            InvalidDeliveryTransitionError: alguma incluída está em rota ou já foi entregue.
            DeliveryInOpenRunError: alguma incluída já está em outra saída aberta.
            DeliveryVersionConflictError: alguma não está na versão que a pessoa viu.
            CustomerDataErasedError: o dado do cliente de alguma incluída já foi apagado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id = command.tenant_id, command.unit_id
        run = run_at_version(
            self._runs, tenant_id, unit_id, command.run_id, command.expected_version
        )
        courier = existing_courier(self._couriers, tenant_id, unit_id, command.courier_id)
        changed = run.replan(courier, [stop.delivery_id for stop in command.stops])
        found = planned_deliveries(self._deliveries, tenant_id, unit_id, command.stops)
        included = [d.include_in_run() for d in found.values() if d.id not in run.delivery_ids]
        self._runs.update(changed, included)
        return run_result(self._deliveries, changed)
