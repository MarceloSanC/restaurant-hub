"""Use case: lançar um pedido num atendimento (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import PlaceOrderCommand
from restaurant_hub.features.ordering.application.dtos.results import (
    OrderResult,
    to_order_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuSelection,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class PlaceOrderUseCase:
    """Copia nome e preço do cardápio para o pedido, que não muda mais com ele.

    O autor sai da autorização. A Stage 11.4, em que o cliente pede pelo código da mesa, entra
    por aqui com `OrderAuthor.table()` (ADR 11.1.0001 §4).
    """

    def __init__(
        self,
        orders: OrderRepository,
        menu: Menu,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._orders = orders
        self._menu = menu
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: PlaceOrderCommand) -> OrderResult:
        """Lança e devolve o pedido, recebido.

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
            TableServiceClosedError: a conta já foi encerrada.
            InvalidOrderError: nenhum item, ou itens demais.
            InvalidOrderItemError, InvalidPriceError: item inválido.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        entries = self._menu.entries_for(
            command.tenant_id,
            command.unit_id,
            tuple(
                MenuSelection(line.product_id, line.name, line.unit_price) for line in command.lines
            ),
        )
        items = tuple(
            OrderItem(
                product_id=line.product_id,
                name=entry.name,
                unit_price=Price(entry.unit_price),
                quantity=line.quantity,
                note=line.note,
            )
            for line, entry in zip(command.lines, entries, strict=True)
        )
        author = OrderAuthor.attendant(scope.user_id)
        order_id = OrderId(str(self._ids.next_id()))
        now = self._clock.now()
        order = self._orders.place(
            command.tenant_id,
            command.unit_id,
            command.service_id,
            lambda service: service.place_order(order_id, author=author, items=items, at=now),
        )
        return to_order_result(order)
