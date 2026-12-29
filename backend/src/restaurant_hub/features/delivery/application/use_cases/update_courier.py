"""Use case: editar um entregador, inclusive desativar e reativar (ADR 12.1.0001)."""

from restaurant_hub.features.delivery.application.dtos.commands import UpdateCourierCommand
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
from restaurant_hub.features.delivery.application.use_cases._records import courier_at_version
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone


class UpdateCourierUseCase:
    """Substitui o cadastro sobre a versão que o editor viu."""

    def __init__(self, couriers: CourierRepository, guard: AccessGuard) -> None:
        self._couriers = couriers
        self._guard = guard

    def execute(self, command: UpdateCourierCommand) -> CourierResult:
        """Grava o cadastro novo; as entregas do entregador não mudam.

        Raises:
            CourierNotFoundError: não existe na unidade.
            CourierVersionConflictError: outra edição entrou antes.
            InvalidCourierNameError, InvalidPhoneError: do domínio.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        courier = courier_at_version(
            self._couriers,
            command.tenant_id,
            command.unit_id,
            command.courier_id,
            command.expected_version,
        )
        edited = courier.edit(name=command.name, phone=Phone(command.phone), active=command.active)
        self._couriers.update(edited)
        return to_courier_result(edited)
