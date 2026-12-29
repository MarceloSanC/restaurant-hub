"""Results — a saída dos use cases do BC catalog. Nenhuma entidade sai da camada."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import PosProduct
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


# Em que pé está um produto do PDV: sem cadastro aqui, já ligado, ou com código que não se grava.
type PosImportStatus = Literal["new", "linked", "invalid"]

# Por que um item da confirmação ficou de fora:
# - `already_linked`: o código já é deste produto;
# - `code_taken`: o código já é de outro produto;
# - `product_has_code`: o produto escolhido já tem outro código;
# - `product_not_found`: o produto escolhido não existe no restaurante;
# - `changed`: o cadastro mudou no meio; basta repetir.
type PosImportSkipReason = Literal[
    "already_linked", "code_taken", "product_has_code", "product_not_found", "changed"
]


@dataclass(frozen=True)
class PosImportItemResult:
    """Um produto do PDV e o que o cadastro tem dele.

    Attributes:
        name: o nome no PDV.
        active: se está ativo no PDV.
        problem: por que o código ou o nome não podem ser gravados como estão, ou `None`.
        product: o produto que já tem este código, ativo ou não.
        same_name: os produtos **sem código** com o mesmo nome, candidatos a serem ligados.
    """

    pos_code: str
    name: str
    active: bool
    status: PosImportStatus
    problem: str | None
    product: ProductResult | None
    same_name: tuple[ProductResult, ...]


@dataclass(frozen=True)
class SkippedPosProductResult:
    """Um item que não foi gravado; `product` é o dono do código ou o produto escolhido."""

    pos_code: str
    reason: PosImportSkipReason
    product: ProductResult | None


@dataclass(frozen=True)
class PosImportResult:
    """O que a confirmação fez, item a item."""

    created: tuple[ProductResult, ...]
    linked: tuple[ProductResult, ...]
    skipped: tuple[SkippedPosProductResult, ...]


def to_pos_import_item_result(
    found: PosProduct, *, problem: str | None, owner: Product | None, same_name: tuple[Product, ...]
) -> PosImportItemResult:
    """Junta o produto do PDV e o que há no cadastro; o já ligado não tem o que resolver."""
    status: PosImportStatus = "invalid" if problem else "new"
    if owner is not None:
        status, problem, same_name = "linked", None, ()
    return PosImportItemResult(
        pos_code=found.code,
        name=found.name,
        active=found.active,
        status=status,
        problem=problem,
        product=to_product_result(owner) if owner is not None else None,
        same_name=tuple(to_product_result(product) for product in same_name),
    )


def to_skipped_pos_product_result(
    pos_code: str, reason: PosImportSkipReason, product: Product | None
) -> SkippedPosProductResult:
    """O item que ficou de fora, com o motivo."""
    return SkippedPosProductResult(
        pos_code=pos_code,
        reason=reason,
        product=to_product_result(product) if product is not None else None,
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
