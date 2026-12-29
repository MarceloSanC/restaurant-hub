"""Use case: corrigir os dados de uma entrega."""

from restaurant_hub.features.delivery.application.dtos.commands import UpdateDeliveryCommand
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
from restaurant_hub.features.delivery.application.use_cases._records import delivery_at_version


class UpdateDeliveryUseCase:
    """Substitui cliente, valor e observação, enquanto a entrega não foi encerrada."""

    def __init__(self, deliveries: DeliveryRepository, guard: AccessGuard) -> None:
        self._deliveries = deliveries
        self._guard = guard

    def execute(self, command: UpdateDeliveryCommand) -> DeliveryResult:
        """Grava a mudança e devolve a entrega na versão nova.

        Raises:
            DeliveryNotFoundError: não existe na unidade.
            DeliveryVersionConflictError: outra mudança entrou antes.
            DeliveryAlreadyFinishedError: já foi encerrada.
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
        delivery = delivery_at_version(
            self._deliveries,
            command.tenant_id,
            command.unit_id,
            command.delivery_id,
            command.expected_version,
        )
        changed = delivery.edit(
            customer=customer_of(command.details),
            amount_due=amount_due_of(command.details),
            note=command.details.note,
        )
        self._deliveries.update(changed)
        return to_delivery_result(changed)
