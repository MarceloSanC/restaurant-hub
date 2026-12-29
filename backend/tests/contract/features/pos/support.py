"""Dados comuns das leis de pos."""

from datetime import UTC, date, datetime
from decimal import Decimal

from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    Money,
    ProductCode,
    ProductName,
    SoldProduct,
    SoldQuantity,
)

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
D1, D2, D3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)
NOW = datetime(2026, 12, 28, 9, 30, 15, 123456, tzinfo=UTC)


def sold(
    code: str, quantity: str = "1", amount: str = "10", name: str | None = None
) -> SoldProduct:
    return SoldProduct(
        code=ProductCode(code),
        name=ProductName(name or f"Produto {code}"),
        quantity=SoldQuantity(Decimal(quantity)),
        amount=Money(Decimal(amount)),
    )


def sales_day(day: date, *products: SoldProduct, at: datetime = NOW, by: str = "ana") -> SalesDay:
    return SalesDay(day, SalesSource.FILE, by, at, products)
