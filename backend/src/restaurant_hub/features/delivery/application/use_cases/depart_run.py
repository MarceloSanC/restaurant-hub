"""Use case: a saída sai, e as entregas dela ficam em rota."""

from restaurant_hub.features.delivery.application.dtos.commands import DepartRunCommand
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
    existing_deliveries,
    run_at_version,
)
from restaurant_hub.features.delivery.application.use_cases._run_results import run_result
from restaurant_hub.shared.application.ports.out.clock import Clock


class DepartRunUseCase:
    """Todas as entregas saem juntas, ou nenhuma sai."""

    def __init__(
        self,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        couriers: CourierRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._runs = runs
        self._deliveries = deliveries
        self._couriers = couriers
        self._clock = clock
        self._guard = guard

    def execute(self, command: DepartRunCommand) -> RunResult:
        """Grava a mudança e devolve a saída na versão nova.

        Raises:
            RunNotFoundError: não existe na unidade.
            RunVersionConflictError: outra mudança entrou antes.
            InvalidRunStatusError: a saída não está em montagem.
            CustomerDataErasedError: o dado do cliente já foi apagado.
            InactiveCourierError: o entregador foi desativado desde a montagem.
            EmptyRunError: a saída não tem parada.
            DeliveryVersionConflictError: alguma entrega mudou durante o pedido.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id, now = command.tenant_id, command.unit_id, self._clock.now()
        run = run_at_version(
            self._runs, tenant_id, unit_id, command.run_id, command.expected_version
        )
        courier = existing_courier(self._couriers, tenant_id, unit_id, run.courier_id)
        departed = run.depart(courier, now)
        found = existing_deliveries(self._deliveries, tenant_id, unit_id, run.delivery_ids)
        self._runs.update(departed, [d.dispatch(courier, now) for d in found.values()])
        return run_result(self._deliveries, departed)
