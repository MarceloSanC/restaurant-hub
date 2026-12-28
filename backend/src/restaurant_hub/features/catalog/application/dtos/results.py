"""Results — a saída dos use cases do BC catalog. Nenhuma entidade sai da camada."""

from dataclasses import dataclass

from restaurant_hub.features.catalog.domain.entities.product import Product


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
