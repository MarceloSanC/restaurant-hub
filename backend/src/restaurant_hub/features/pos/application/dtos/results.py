"""Results do BC pos — o que sai da camada application, sem entidade de domínio."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.pos.application.ports.out.sales_day_repository import SalesDayTotal
from restaurant_hub.features.pos.application.ports.out.sales_feed import FeedShop
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    LinkedUnit,
    ShopLink,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay


@dataclass(frozen=True)
class ImportedDayResult:
    """Um dia gravado, pelo arquivo ou pela sincronização.

    Attributes:
        replaced: já havia venda neste dia, e ela foi substituída.
    """

    day: date
    replaced: bool
    product_count: int
    amount: Decimal


@dataclass(frozen=True)
class ImportSalesFileResult:
    """O que o arquivo gravou, em ordem de dia."""

    days: tuple[ImportedDayResult, ...]


@dataclass(frozen=True)
class SoldProductResult:
    """Um produto vendido no dia; `amount` é o total cobrado, não o preço unitário."""

    product_code: str
    product_name: str
    quantity: Decimal
    amount: Decimal


@dataclass(frozen=True)
class SalesDayResult:
    """A venda de um dia, em ordem de código do produto.

    Attributes:
        source: `file` ou `sync`.
        imported_by: a conta que enviou o arquivo ou pediu a sincronização; `None` na agendada.
        imported_by_name: o nome dela (ADR 0.0.0039); `None` sem conta ou sem nome.
    """

    day: date
    source: str
    imported_by: str | None
    imported_at: datetime
    amount: Decimal
    products: tuple[SoldProductResult, ...]
    imported_by_name: str | None = None


@dataclass(frozen=True)
class SalesDayTotalResult:
    """O total de um dia do mês."""

    day: date
    source: str
    imported_at: datetime
    product_count: int
    amount: Decimal


@dataclass(frozen=True)
class SalesMonthResult:
    """Os totais do mês.

    Attributes:
        first_day: o dia 1.
        amount: a soma dos dias importados.
        days: só os dias importados; os que faltam não entram, e não são zero.
    """

    first_day: date
    amount: Decimal
    days: tuple[SalesDayTotalResult, ...]


@dataclass(frozen=True)
class SyncSalesResult:
    """O que a sincronização fez.

    Attributes:
        days: os dias gravados, em ordem.
        kept_days: os dias em que ficou a venda enviada por arquivo: na sincronização pedida, os
            que o PDV não tem; na agendada, todos.
        refund_count: devoluções do período, que não são descontadas do faturamento.
        unmatched_sale_count: vendas em que a soma dos itens difere do total cobrado.
    """

    days: tuple[ImportedDayResult, ...]
    kept_days: tuple[date, ...]
    refund_count: int
    unmatched_sale_count: int


@dataclass(frozen=True)
class ShopLinkResult:
    """A loja do PDV de uma unidade; `shop_name` é o nome que ela tinha ao ser ligada."""

    unit_id: str
    shop_id: str
    shop_name: str
    linked_at: datetime


@dataclass(frozen=True)
class PosConnectionResult:
    """A situação da ligação. Não leva a chave, nem parte dela.

    Attributes:
        saved_at: quando as chaves foram gravadas; `None` se não há.
        links: as unidades ligadas, em ordem de id; ficam mesmo sem as chaves.
    """

    saved_at: datetime | None
    links: tuple[ShopLinkResult, ...]


@dataclass(frozen=True)
class PosShopResult:
    """Uma loja da conta do PDV."""

    shop_id: str
    name: str
    active: bool


@dataclass(frozen=True)
class LinkedUnitResult:
    """O endereço de uma unidade ligada a uma loja do PDV."""

    tenant_id: str
    unit_id: str


def to_linked_unit_result(unit: LinkedUnit) -> LinkedUnitResult:
    """`LinkedUnit` → result."""
    return LinkedUnitResult(tenant_id=unit.tenant_id, unit_id=unit.unit_id)


def to_imported_day_result(sales: SalesDay, *, replaced: bool) -> ImportedDayResult:
    """`SalesDay` recém-gravado → result."""
    return ImportedDayResult(
        day=sales.day,
        replaced=replaced,
        product_count=len(sales.products),
        amount=sales.amount,
    )


def to_shop_link_result(link: ShopLink) -> ShopLinkResult:
    """`ShopLink` → result, sem o autor."""
    return ShopLinkResult(
        unit_id=link.unit_id,
        shop_id=link.shop_id,
        shop_name=link.shop_name,
        linked_at=link.linked_at,
    )


def to_pos_shop_result(shop: FeedShop) -> PosShopResult:
    """`FeedShop` → result."""
    return PosShopResult(shop_id=shop.shop_id, name=shop.name, active=shop.active)


def to_sales_day_result(sales: SalesDay) -> SalesDayResult:
    """`SalesDay` → result."""
    return SalesDayResult(
        day=sales.day,
        source=sales.source.value,
        imported_by=sales.imported_by,
        imported_at=sales.imported_at,
        amount=sales.amount,
        products=tuple(
            SoldProductResult(
                product_code=product.code.value,
                product_name=product.name.value,
                quantity=product.quantity.value,
                amount=product.amount.value,
            )
            for product in sales.products
        ),
    )


def to_sales_day_total_result(total: SalesDayTotal) -> SalesDayTotalResult:
    """`SalesDayTotal` → result."""
    return SalesDayTotalResult(
        day=total.day,
        source=total.source.value,
        imported_at=total.imported_at,
        product_count=total.product_count,
        amount=total.amount,
    )
