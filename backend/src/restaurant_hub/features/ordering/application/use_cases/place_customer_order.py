"""Use case: o cliente pede da mesa, sem login (Stage 11.4)."""

from restaurant_hub.features.ordering.application.dtos.commands import (
    OrderLine,
    PlaceCustomerOrderCommand,
)
from restaurant_hub.features.ordering.application.dtos.results import (
    CustomerOrderResult,
    to_customer_order_result,
)
from restaurant_hub.features.ordering.application.errors import OrderRequestReusedError
from restaurant_hub.features.ordering.application.ports.out.menu import Menu
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.application.ports.out.till import Till
from restaurant_hub.features.ordering.application.use_cases._priced_items import priced_items
from restaurant_hub.features.ordering.application.use_cases._table_access import TableAccess
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.exceptions.errors import TableServiceClosedError
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class PlaceCustomerOrderUseCase:
    """Lança o pedido em nome da mesa, uma vez por `request_key`."""

    def __init__(  # noqa: PLR0913 — a entrada, os dois repositórios, o cardápio, o id, a hora e o caixa
        self,
        access: TableAccess,
        services: TableServiceRepository,
        orders: OrderRepository,
        menu: Menu,
        ids: IdGenerator,
        clock: Clock,
        till: Till,
    ) -> None:
        self._access = access
        self._services = services
        self._orders = orders
        self._menu = menu
        self._ids = ids
        self._clock = clock
        self._till = till

    def execute(self, command: PlaceCustomerOrderCommand) -> CustomerOrderResult:
        """Lança e devolve o pedido; o envio repetido devolve o que já foi lançado.

        A repetição é procurada antes do cardápio: o produto que esgotou entre um envio e outro
        não pode recusar um pedido que a cozinha já recebeu.

        Raises:
            TooManyRequestsError, TableNotAvailableError: como em `TableAccess.admit`.
            TableOrderingPausedError: idem; o restaurante não pode gravar hoje.
            TableServiceClosedError: `visit_id` não é o atendimento aberto na mesa agora.
            OrderRequestReusedError: a chave já serviu a um pedido diferente.
            ProductNotOnMenuError, ProductSoldOutError: o cardápio de agora não o vende.
            InvalidOrderError, InvalidOrderItemError: pedido inválido por si só.
        """
        # O código da mesa antes de tudo (ADR 11.4.0001).
        table = self._access.admit(command.credential, placing=True)
        service = self._services.find_open_by_table(table.tenant_id, table.unit_id, table.id)
        if service is None or service.id != command.visit_id:
            raise TableServiceClosedError(command.visit_id)
        order = self._orders.find_by_request_key(
            table.tenant_id, table.unit_id, service.id, command.request_key
        )
        if order is None:
            order = self._place(table, command)
        if not _asks_for(order, command.lines):
            raise OrderRequestReusedError
        return to_customer_order_result(order)

    def _place(self, table: DiningTable, command: PlaceCustomerOrderCommand) -> Order:
        """Grava; se um envio igual entrou nesse meio-tempo, o repositório devolve o dele."""
        items = priced_items(self._menu.read(table.tenant_id, table.unit_id), command.lines)
        order_id = OrderId(str(self._ids.next_id()))
        now = self._clock.now()
        return self._orders.place(
            table.tenant_id,
            table.unit_id,
            command.visit_id,
            lambda service: service.place_order(
                order_id,
                author=OrderAuthor.table(),
                items=items,
                at=now,
                request_key=command.request_key,
            ),
            # O envio fica gravado com o pedido; quem o leva ao PDV é o comando (ADR 11.5.0001).
            to_till=self._till.is_connected(table.tenant_id, table.unit_id),
        )


def _asks_for(order: Order, lines: tuple[OrderLine, ...]) -> bool:
    """Se o pedido é o destas linhas; nome e preço ficam de fora, porque o cardápio muda."""
    asked = [(line.product_id, line.quantity, line.note) for line in lines]
    return asked == [(item.product_id, item.quantity, item.note) for item in order.items]
