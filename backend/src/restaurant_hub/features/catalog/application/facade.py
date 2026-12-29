"""Fachada de leitura de catalog — o único módulo de catalog que outro BC pode importar.

A forma da `StaffReadFacade` (ADR 4.4.0004): entra e sai primitivo, **não autoriza** (quem
consome já autorizou com a permissão dele) e nunca cruza tenant.

**Do produto**, as duas leituras que o ADR 0.0.0034 prevê: pelo id que outro módulo guarda (a
ficha técnica) e pelo código do PDV, para casar a venda com o produto (§2). Trazem também os
**desativados**: a venda de ontem de um produto desativado hoje ainda dá
baixa. Quem pede um id ou código que não existe recebe a lista sem ele, e trata como pendente.

**Do cardápio** (Stage 11.3, ADR 11.3.0001), `read_unit_menu`: só o que está à venda, e só o que
o **cliente final** pode ver, porque a rota pública (Stage 11.4) o serve. Sem código do PDV,
sem produto desativado, fora do cardápio ou sem preço. O esgotado vem marcado.

O primeiro consumidor é a ficha técnica, de inventory (Stage 9.5), que também lista os ativos.
"""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidPosCodeError
from restaurant_hub.features.catalog.domain.services.menu import build_menu
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode


@dataclass(frozen=True)
class CatalogProduct:
    """Um produto em primitivos, para outro BC."""

    product_id: str
    name: str
    active: bool
    pos_code: str | None


@dataclass(frozen=True)
class CatalogMenuProduct:
    """Um produto do cardápio, só com o que o cliente final pode ver."""

    product_id: str
    name: str
    description: str | None
    price: Decimal
    sold_out: bool


@dataclass(frozen=True)
class CatalogMenuGroup:
    """Um grupo do cardápio, nunca vazio; `name` é `None` para os produtos sem grupo."""

    name: str | None
    products: tuple[CatalogMenuProduct, ...]


def _record(product: Product) -> CatalogProduct:
    return CatalogProduct(
        product_id=str(product.id),
        name=product.name,
        active=product.active,
        pos_code=product.pos_code.value if product.pos_code is not None else None,
    )


def _known_codes(pos_codes: frozenset[str]) -> frozenset[PosCode]:
    """Os códigos que um produto poderia ter; os demais não casam com nenhum."""
    known: set[PosCode] = set()
    for raw in pos_codes:
        try:
            known.add(PosCode(raw))
        except InvalidPosCodeError:
            continue
    return frozenset(known)


class CatalogReadFacade:
    """As leituras de catalog que outro BC pode fazer, sem autorizar."""

    def __init__(self, products: ProductRepository, menu: MenuRepository) -> None:
        self._products = products
        self._menu = menu

    def list_products(
        self, tenant_id: str, product_ids: frozenset[str]
    ) -> tuple[CatalogProduct, ...]:
        """Os produtos pedidos que são do restaurante, ativos ou não."""
        found = self._products.list_by_ids(
            TenantId(tenant_id), frozenset(ProductId(raw) for raw in product_ids)
        )
        return tuple(_record(product) for product in found)

    def list_products_by_pos_codes(
        self, tenant_id: str, pos_codes: frozenset[str]
    ) -> tuple[CatalogProduct, ...]:
        """Os produtos do restaurante que têm um dos códigos, ativos ou não.

        O código que catalog nunca guardaria (vazio, longo demais) é omitido, como o
        desconhecido: um código estranho num arquivo de venda não derruba o dia (ADR 0.0.0034
        §2).
        """
        found = self._products.list_by_pos_codes(TenantId(tenant_id), _known_codes(pos_codes))
        return tuple(_record(product) for product in found)

    def read_unit_menu(self, tenant_id: str, unit_id: str) -> tuple[CatalogMenuGroup, ...]:
        """O cardápio da unidade, na ordem de exibição.

        Catalog não conhece as unidades: a que não existe devolve o cardápio sem nada
        esgotado. Quem consome resolveu a unidade antes (a mesa, na Stage 11.4).
        """
        groups = build_menu(self._menu.list_lines(TenantId(tenant_id), UnitId(unit_id)))
        return tuple(
            CatalogMenuGroup(
                name=group.name,
                products=tuple(
                    CatalogMenuProduct(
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

    def list_active_products(self, tenant_id: str) -> tuple[CatalogProduct, ...]:
        """Todos os produtos ativos do restaurante, por nome, sem página."""
        found = self._products.list_by_tenant(
            TenantId(tenant_id), include_inactive=False, limit=None, offset=0
        )
        return tuple(_record(product) for product in found)
