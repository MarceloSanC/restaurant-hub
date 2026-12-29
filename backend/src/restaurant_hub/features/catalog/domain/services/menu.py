"""A regra do cardápio de uma unidade: o que aparece, em que ordem e em que grupo.

Mora num lugar só porque duas leituras a usam: a da equipe (`get_unit_menu`) e a da fachada, que
serve o cliente final (Stage 11.4).

**Aparece** o produto ativo, posto no cardápio e com preço. O **esgotado aparece marcado**: a
equipe precisa vê-lo para desmarcar, e quem mostra ao cliente decide como exibir.

`OfferedProduct` não tem código do PDV, versão nem "ativo": o que o cliente não deve ver não
chega a sair daqui.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.catalog.domain.value_objects.price import Price


@dataclass(frozen=True)
class MenuLine:
    """Um produto, o item de cardápio dele e se está esgotado na unidade consultada."""

    product: Product
    item: MenuItem
    sold_out: bool


@dataclass(frozen=True)
class OfferedProduct:
    """O que o cardápio mostra de um produto."""

    product_id: ProductId
    name: str
    description: str | None
    price: Price
    sold_out: bool


@dataclass(frozen=True)
class MenuGroup:
    """Um grupo do cardápio; `name` é `None` para os produtos sem grupo."""

    name: str | None
    products: tuple[OfferedProduct, ...]


def build_menu(lines: Iterable[MenuLine]) -> tuple[MenuGroup, ...]:
    """O cardápio, agrupado; nenhum grupo sai vazio.

    Os produtos saem pela ordem definida, com empate por nome e depois por id. Os grupos saem
    pela ordem do primeiro produto de cada um: o grupo é um rótulo, sem ordem própria.
    """
    groups: dict[str | None, list[OfferedProduct]] = {}
    for line in sorted(lines, key=lambda ln: (ln.item.position, ln.product.name, ln.product.id)):
        price = line.item.price
        if not line.product.active or not line.item.on_menu or price is None:
            continue
        groups.setdefault(line.product.group, []).append(
            OfferedProduct(
                product_id=line.product.id,
                name=line.product.name,
                description=line.item.description,
                price=price,
                sold_out=line.sold_out,
            )
        )
    return tuple(MenuGroup(name, tuple(products)) for name, products in groups.items())
