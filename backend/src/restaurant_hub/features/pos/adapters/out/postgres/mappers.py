"""Domínio ↔ linhas das tabelas de pos; a reidratação passa pelos construtores."""

from collections.abc import Iterator, Sequence
from datetime import UTC
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    Money,
    ProductCode,
    ProductName,
    SoldProduct,
    SoldQuantity,
)


def day_to_row(tenant_id: TenantId, unit_id: UnitId, sales: SalesDay) -> dict[str, Any]:
    """`SalesDay` → colunas de `sales_days`."""
    return {
        "tenant_id": tenant_id,
        "unit_id": unit_id,
        "day": sales.day,
        "source": sales.source.value,
        "imported_by": sales.imported_by,
        "imported_at": sales.imported_at,
    }


def products_to_rows(
    tenant_id: TenantId, unit_id: UnitId, sales: SalesDay
) -> Iterator[dict[str, Any]]:
    """`SalesDay` → linhas de `sales_day_products`."""
    for product in sales.products:
        yield {
            "tenant_id": tenant_id,
            "unit_id": unit_id,
            "day": sales.day,
            "product_code": product.code.value,
            "product_name": product.name.value,
            "quantity": product.quantity.value,
            "amount": product.amount.value,
        }


def rows_to_day(rows: Sequence[Row[Any]]) -> SalesDay:
    """As linhas do dia com os seus produtos → `SalesDay`, com o instante em UTC.

    O dia sem venda vem como uma linha só, com `product_code` nulo (o `LEFT JOIN`).
    """
    head = rows[0]
    return SalesDay(
        day=head.day,
        source=SalesSource(head.source),
        imported_by=head.imported_by,
        # O psycopg devolve `timestamptz` no fuso da sessão.
        imported_at=head.imported_at.astimezone(UTC),
        products=tuple(
            SoldProduct(
                code=ProductCode(row.product_code),
                name=ProductName(row.product_name),
                quantity=SoldQuantity(row.quantity),
                amount=Money(row.amount),
            )
            for row in rows
            if row.product_code is not None
        ),
    )
