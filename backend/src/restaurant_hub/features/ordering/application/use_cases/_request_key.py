"""O envio repetido de um pedido: a mesma chave só vale para o mesmo conteúdo."""

from restaurant_hub.features.ordering.application.dtos.commands import OrderLine
from restaurant_hub.features.ordering.application.errors import OrderRequestReusedError
from restaurant_hub.features.ordering.domain.entities.order import Order


def refuse_reused_key(order: Order, lines: tuple[OrderLine, ...]) -> None:
    """Confere que `order`, novo ou repetido, é o destas linhas (L-OR6).

    Nome e preço ficam de fora, porque o cardápio muda.

    Raises:
        OrderRequestReusedError: a chave já serviu a um pedido diferente.
    """
    asked = [(line.product_id, line.quantity, line.note) for line in lines]
    if asked != [(item.product_id, item.quantity, item.note) for item in order.items]:
        raise OrderRequestReusedError
