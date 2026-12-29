"""Results — a saída dos use cases do BC catalog. Nenhuma entidade sai da camada."""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.services.menu import MenuGroup


@dataclass(frozen=True)
class ProductResult:
    """O cadastro de um produto, em primitivos."""

    id: str
    name: str
    group: str | None
    pos_code: str | None
    active: bool
    version: int


@dataclass(frozen=True)
class ProductPageResult:
    """Uma página de produtos; `has_more` diz se há outra depois dela."""

    products: tuple[ProductResult, ...]
    has_more: bool


def to_product_result(product: Product) -> ProductResult:
    """Projeta a entidade no resultado."""
    return ProductResult(
        id=str(product.id),
        name=product.name,
        group=product.group,
        pos_code=product.pos_code.value if product.pos_code is not None else None,
        active=product.active,
        version=product.version,
    )


@dataclass(frozen=True)
class MenuItemResult:
    """Os dados de cardápio de um produto, para quem edita; `version` é a do cardápio."""

    product_id: str
    name: str
    group: str | None
    active: bool
    price: Decimal | None
    description: str | None
    position: int
    on_menu: bool
    version: int


@dataclass(frozen=True)
class MenuItemPageResult:
    """Uma página de dados de cardápio; `has_more` diz se há outra depois dela."""

    items: tuple[MenuItemResult, ...]
    has_more: bool


@dataclass(frozen=True)
class OfferedProductResult:
    """Um produto no cardápio de uma unidade."""

    product_id: str
    name: str
    description: str | None
    price: Decimal
    sold_out: bool


@dataclass(frozen=True)
class MenuGroupResult:
    """Um grupo do cardápio; `name` é `None` para os produtos sem grupo."""

    name: str | None
    products: tuple[OfferedProductResult, ...]


@dataclass(frozen=True)
class UnitMenuResult:
    """O cardápio de uma unidade."""

    groups: tuple[MenuGroupResult, ...]


def to_menu_item_result(product: Product, item: MenuItem) -> MenuItemResult:
    """Junta o produto e o item dele."""
    return MenuItemResult(
        product_id=str(product.id),
        name=product.name,
        group=product.group,
        active=product.active,
        price=item.price.amount if item.price is not None else None,
        description=item.description,
        position=item.position,
        on_menu=item.on_menu,
        version=item.version,
    )


def to_unit_menu_result(groups: tuple[MenuGroup, ...]) -> UnitMenuResult:
    """Projeta o cardápio em primitivos."""
    return UnitMenuResult(
        groups=tuple(
            MenuGroupResult(
                name=group.name,
                products=tuple(
                    OfferedProductResult(
                        product_id=str(product.product_id),
                        name=product.name,
                        description=product.description,
                        price=product.price.amount,
                        sold_out=product.sold_out,
                    )
                    for product in group.products
                ),
            )
            for group in groups
        )
    )
