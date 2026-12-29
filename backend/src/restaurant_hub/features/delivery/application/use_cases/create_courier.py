"""Use case: cadastrar um entregador na unidade."""

from restaurant_hub.features.delivery.application.dtos.commands import CreateCourierCommand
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
from restaurant_hub.features.delivery.application.use_cases._request_key import same_courier
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.value_objects.identifiers import CourierId
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateCourierUseCase:
    """Cria o entregador, ativo e na primeira versão."""

    def __init__(self, couriers: CourierRepository, ids: IdGenerator, guard: AccessGuard) -> None:
        self._couriers = couriers
        self._ids = ids
        self._guard = guard

    def execute(self, command: CreateCourierCommand) -> CourierResult:
        """Valida, grava e devolve o entregador; o envio repetido recebe o já gravado.

        Raises:
            CourierRequestReusedError: a chave já serviu a outro cadastro.
            InvalidCourierNameError, InvalidPhoneError: do domínio.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        courier = Courier(
            id=CourierId(str(self._ids.next_id())),
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            name=command.name,
            phone=Phone(command.phone),
        )
        stored = self._couriers.add(courier, command.request_key)
        return to_courier_result(same_courier(stored, courier))
