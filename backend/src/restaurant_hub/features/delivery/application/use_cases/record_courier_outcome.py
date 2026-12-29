"""Use case: o entregador marca o desfecho de uma parada, sem login (Stage 12.4).

**Não pergunta a billing se o restaurante grava**, ao contrário do pedido em mesa: só alcança parada
de saída que já está na rua, e o restaurante suspenso não consegue pôr outra (ADR 12.4.0001 §5).
"""

from restaurant_hub.features.delivery.application.dtos.commands import (
    RecordCourierOutcomeCommand,
)
from restaurant_hub.features.delivery.application.dtos.results import (
    CourierOutcomeResult,
    to_courier_outcome_result,
)
from restaurant_hub.features.delivery.application.errors import (
    CourierLinkNotAvailableError,
    DeliveryVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._courier_access import CourierAccess
from restaurant_hub.features.delivery.application.use_cases._records import existing_run
from restaurant_hub.features.delivery.application.use_cases._stop_outcome import settle_stop
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryNotInRunError,
    InvalidDeliveryTransitionError,
    InvalidRunStatusError,
    StopAlreadySettledError,
)
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from restaurant_hub.shared.application.ports.out.clock import Clock


class RecordCourierOutcomeUseCase:
    """Entregue, ou não entregue com o motivo; repetir o mesmo desfecho responde o mesmo."""

    def __init__(
        self,
        access: CourierAccess,
        runs: DeliveryRunRepository,
        deliveries: DeliveryRepository,
        clock: Clock,
    ) -> None:
        self._access = access
        self._runs = runs
        self._deliveries = deliveries
        self._clock = clock

    def execute(self, command: RecordCourierOutcomeCommand) -> CourierOutcomeResult:
        """Grava o desfecho, ou devolve o que já está gravado se é o mesmo.

        Raises:
            TooManyRequestsError, CourierLinkNotAvailableError: como em `CourierAccess.admit`; e
                também se a saída encerrou e o pedido não repete o que ficou gravado nela.
            DeliveryNotInRunError: a entrega não é parada da saída do link.
            StopAlreadySettledError, InvalidDeliveryTransitionError: a parada já tem outro desfecho.
            InvalidRunStatusError: a saída ainda está em montagem.
            DeliveryVersionConflictError: a entrega mudou durante o pedido; vale tentar de novo.
        """
        # O link antes de tudo (ADR 12.4.0001).
        run = self._access.admit(command.credential, settling=True)
        try:
            run = settle_stop(
                self._runs,
                self._deliveries,
                run.tenant_id,
                run.unit_id,
                run.id,
                command.delivery_id,
                command.reason,
                SettledBy.COURIER_LINK,
                self._clock.now(),
            )
        except (
            StopAlreadySettledError,
            InvalidDeliveryTransitionError,
            DeliveryVersionConflictError,
            DeliveryNotInRunError,
            InvalidRunStatusError,
        ):
            # Quem chegou junto (a equipe, ou o mesmo envio) pode ter gravado este desfecho.
            run = existing_run(self._runs, run.tenant_id, run.unit_id, run.id)
            if not _already_says(run, command):
                if run.status.is_open:
                    raise
                raise CourierLinkNotAvailableError from None
        return to_courier_outcome_result(run, command.delivery_id)


def _already_says(run: DeliveryRun, command: RecordCourierOutcomeCommand) -> bool:
    stop = run.stop_of(command.delivery_id)
    return stop is not None and stop.was_settled_as(command.reason)
