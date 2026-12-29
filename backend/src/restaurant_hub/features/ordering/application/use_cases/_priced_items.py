"""Do que se pediu ao que se cobra: os itens com o nome e o preço do cardápio de agora."""

from restaurant_hub.features.ordering.application.dtos.commands import OrderLine
from restaurant_hub.features.ordering.application.errors import (
    ProductNotOnMenuError,
    ProductSoldOutError,
)
from restaurant_hub.features.ordering.application.ports.out.menu import MenuGroup
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price


def priced_items(
    menu: tuple[MenuGroup, ...], lines: tuple[OrderLine, ...]
) -> tuple[OrderItem, ...]:
    """Um item por linha, na mesma ordem; um produto recusado recusa o pedido inteiro.

    Raises:
        ProductNotOnMenuError: o cardápio da unidade não tem o produto.
        ProductSoldOutError: o produto está esgotado na unidade.
        InvalidOrderItemError: quantidade ou observação inválida.
    """
    on_sale = {product.product_id: product for group in menu for product in group.products}
    items: list[OrderItem] = []
    for line in lines:
        product = on_sale.get(line.product_id)
        if product is None:
            raise ProductNotOnMenuError(line.product_id)
        if product.sold_out:
            raise ProductSoldOutError(product.name)
        items.append(
            OrderItem(
                product_id=product.product_id,
                name=product.name,
                unit_price=Price(product.price),
                quantity=line.quantity,
                note=line.note,
            )
        )
    return tuple(items)
