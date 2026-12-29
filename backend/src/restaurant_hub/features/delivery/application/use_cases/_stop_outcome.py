"""O desfecho de uma parada, **sem autorização**: quem chama já autorizou o seu ator.

O gerente chega por `RecordStopOutcomeUseCase`; o entregador, pelo link, por
`RecordCourierOutcomeUseCase`.
"""

from datetime import datetime

from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.use_cases._records import (
    existing_deliveries,
    existing_run,
)
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.exceptions.errors import StopAlreadySettledError
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy


def settle_stop(  # noqa: PLR0913 — os dois repositórios, o endereço da parada e o desfecho
    runs: DeliveryRunRepository,
    deliveries: DeliveryRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    run_id: RunId,
    delivery_id: DeliveryId,
    reason: NotDeliveredReason | None,
    by: SettledBy,
    at: datetime,
) -> DeliveryRun:
    """Encerra a entrega da parada e acerta a saída; `reason` ausente é "entregue".

    Não pede versão: a decisão é sobre a parada sem desfecho, e é isso que se confere. A versão da
    entrega é a lida aqui.

    Raises:
        RunNotFoundError: a saída não existe na unidade.
        DeliveryNotInRunError: a entrega não é parada dela.
        StopAlreadySettledError: a parada já tem desfecho.
        InvalidRunStatusError: a saída não está em rota.
        DeliveryVersionConflictError: a entrega mudou entre a leitura e a gravação.
        InvalidDeliveryTransitionError: a entrega foi encerrada entre a leitura da saída e a dela.
    """
    run = existing_run(runs, tenant_id, unit_id, run_id)
    run.require_awaiting(delivery_id)
    delivery = existing_deliveries(deliveries, tenant_id, unit_id, (delivery_id,))[delivery_id]
    closed = delivery.complete(at) if reason is None else delivery.fail(reason, at)

    def settle(current: DeliveryRun) -> DeliveryRun:
        # A entrega pode ter falhado aqui e saído em outra saída entre as duas leituras: a
        # autorização de quem chama é sobre a saída pedida, e não alcança a outra.
        if current.id != run_id:
            raise StopAlreadySettledError(delivery_id)
        return current.record(closed, by)

    runs.close_delivery(closed, settle)
    return existing_run(runs, tenant_id, unit_id, run_id)
