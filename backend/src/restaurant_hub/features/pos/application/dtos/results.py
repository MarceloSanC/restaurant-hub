"""Results do BC pos — o que sai da camada application, sem entidade de domínio."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.pos.application.ports.out.sales_day_repository import SalesDayTotal
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay


@dataclass(frozen=True)
class ImportedDayResult:
    """Um dia gravado pela importação.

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
        imported_by: a conta que enviou o arquivo; `None` na fonte automática.
    """

    day: date
    source: str
    imported_by: str | None
    imported_at: datetime
    amount: Decimal
    products: tuple[SoldProductResult, ...]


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
