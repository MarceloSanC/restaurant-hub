"""Use case: digitar uma entrega."""

from restaurant_hub.features.delivery.application.dtos.commands import CreateDeliveryCommand
from restaurant_hub.features.delivery.application.dtos.results import (
    DeliveryResult,
    to_delivery_result,
)
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.use_cases._details import (
    amount_due_of,
    customer_of,
)
from restaurant_hub.features.delivery.application.use_cases._request_key import same_delivery
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateDeliveryUseCase:
    """Cria a entrega, pendente; o instante da criação decide o dia dela."""

    def __init__(
        self, deliveries: DeliveryRepository, ids: IdGenerator, clock: Clock, guard: AccessGuard
    ) -> None:
        self._deliveries = deliveries
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: CreateDeliveryCommand) -> DeliveryResult:
        """Valida, grava e devolve a entrega; o envio repetido recebe a já gravada.

        Raises:
            DeliveryRequestReusedError: a chave já serviu a outra entrega.
            InvalidCustomerError, InvalidPhoneError, InvalidAmountDueError,
            InvalidDeliveryNoteError: do domínio.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        delivery = Delivery(
            id=DeliveryId(str(self._ids.next_id())),
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            customer=customer_of(command.details),
            amount_due=amount_due_of(command.details),
            note=command.details.note,
            created_at=self._clock.now(),
        )
        stored = self._deliveries.add(delivery, command.request_key)
        return to_delivery_result(same_delivery(stored, delivery))
