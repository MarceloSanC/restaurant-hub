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
from restaurant_hub.features.ordering.application.ports.out.menu import Menu
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.till import Till
from restaurant_hub.features.ordering.application.use_cases._priced_items import priced_items
from restaurant_hub.features.ordering.application.use_cases._request_key import refuse_reused_key
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class PlaceOrderUseCase:
    """Copia nome e preço do cardápio para o pedido, que não muda mais com ele.

    O autor sai da autorização. O pedido do cliente é `PlaceCustomerOrderUseCase`.
    """

    def __init__(  # noqa: PLR0913 — o repositório, o cardápio, o id, a hora, o caixa e o guard
        self,
        orders: OrderRepository,
        menu: Menu,
        ids: IdGenerator,
        clock: Clock,
        till: Till,
        guard: AccessGuard,
    ) -> None:
        self._orders = orders
        self._menu = menu
        self._ids = ids
        self._clock = clock
        self._till = till
        self._guard = guard

    def execute(self, command: PlaceOrderCommand) -> OrderResult:
        """Lança e devolve o pedido, recebido; o envio repetido devolve o que já foi lançado.

        A repetição é procurada antes do cardápio, como em `PlaceCustomerOrderUseCase`.

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
            TableServiceClosedError: a conta já foi encerrada.
            InvalidOrderError: nenhum item, ou itens demais.
            InvalidOrderItemError: quantidade ou observação inválida.
            ProductNotOnMenuError, ProductSoldOutError: o cardápio de agora não o vende.
            OrderRequestReusedError: a chave já serviu a um pedido diferente.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        if command.request_key is not None:
            sent = self._orders.find_by_request_key(
                command.tenant_id, command.unit_id, command.service_id, command.request_key
            )
            if sent is not None:
                refuse_reused_key(sent, command.lines)
                return to_order_result(sent)
        items = priced_items(self._menu.read(command.tenant_id, command.unit_id), command.lines)
        author = OrderAuthor.attendant(scope.user_id)
        order_id = OrderId(str(self._ids.next_id()))
        now = self._clock.now()
        order = self._orders.place(
            command.tenant_id,
            command.unit_id,
            command.service_id,
            lambda service: service.place_order(
                order_id, author=author, items=items, at=now, request_key=command.request_key
            ),
            # O envio fica gravado com o pedido; quem o leva ao PDV é o comando (ADR 11.5.0001).
            to_till=self._till.is_connected(command.tenant_id, command.unit_id),
        )
        # Um envio igual pode ter entrado depois da busca: o repositório devolve o dele.
        refuse_reused_key(order, command.lines)
        return to_order_result(order)
