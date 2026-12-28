"""Use case: passar um pedido adiante, ou cancelá-lo (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import ChangeOrderStatusCommand
from restaurant_hub.features.ordering.application.dtos.results import (
    OrderResult,
    to_order_result,
)
from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    OrderVersionConflictError,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.shared.application.ports.out.clock import Clock


class ChangeOrderStatusUseCase:
    """Muda o estado sobre a versão que a pessoa viu na tela."""

    def __init__(
        self,
        orders: OrderRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._orders = orders
        self._clock = clock
        self._guard = guard

    def execute(self, command: ChangeOrderStatusCommand) -> OrderResult:
        """Grava e devolve o pedido na versão nova.

        A versão é conferida duas vezes: aqui, contra a leitura, e na gravação (L-OR3), que pega
        a mudança que entrou entre uma e outra.

        Raises:
            OrderNotFoundError: a unidade não tem este pedido.
            OrderVersionConflictError: outra pessoa mudou o pedido antes.
            InvalidStatusTransitionError: o pedido não passa do estado atual para este.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        order = self._orders.find_by_id(command.tenant_id, command.unit_id, command.order_id)
        if order is None:
            raise OrderNotFoundError(command.order_id)
        if order.version != command.expected_version:
            raise OrderVersionConflictError(command.expected_version, order.version)
        moved = order.move_to(command.status, by=scope.user_id, at=self._clock.now())
        self._orders.update_status(moved)
        return to_order_result(moved)
