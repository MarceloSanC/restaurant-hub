"""Domínio ↔ linha das tabelas de ordering; a reidratação passa pelos construtores."""

from collections.abc import Iterable
from datetime import UTC
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order, StatusChange
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import (
    AuthorKind,
    OrderAuthor,
)
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode

# O psycopg devolve `timestamptz` no fuso da sessão; por isso o `astimezone(UTC)` das leituras.


def table_to_row(table: DiningTable) -> dict[str, Any]:
    """`DiningTable` → colunas de `dining_tables`."""
    return {
        "id": table.id,
        "tenant_id": table.tenant_id,
        "unit_id": table.unit_id,
        "name": table.name,
        "code": table.code.value,
        "active": table.active,
    }


def row_to_table(row: Row[Any]) -> DiningTable:
    """Linha de `dining_tables` → `DiningTable`."""
    return DiningTable(
        id=DiningTableId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        name=row.name,
        code=TableCode(row.code),
        active=row.active,
    )


def service_to_row(service: TableService) -> dict[str, Any]:
    """`TableService` → colunas de `table_services`."""
    return {
        "id": service.id,
        "tenant_id": service.tenant_id,
        "unit_id": service.unit_id,
        "table_id": service.table_id,
        "opened_by": service.opened_by,
        "opened_at": service.opened_at,
        "closed_by": service.closed_by,
        "closed_at": service.closed_at,
    }


def row_to_service(row: Row[Any]) -> TableService:
    """Linha de `table_services` → `TableService`, com os instantes em UTC."""
    return TableService(
        id=TableServiceId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        table_id=DiningTableId(row.table_id),
        opened_by=row.opened_by,
        opened_at=row.opened_at.astimezone(UTC),
        closed_by=row.closed_by,
        closed_at=None if row.closed_at is None else row.closed_at.astimezone(UTC),
    )


def status_to_row(order: Order) -> dict[str, Any]:
    """As colunas que a mudança de estado grava, e só elas."""
    change = order.last_change
    return {
        "status": order.status.value,
        "status_changed_by": None if change is None else change.changed_by,
        "status_changed_at": None if change is None else change.changed_at,
        "version": order.version,
    }


def order_to_row(order: Order) -> dict[str, Any]:
    """`Order` → colunas de `orders`; os itens vão por `items_to_rows`."""
    return {
        "id": order.id,
        "tenant_id": order.tenant_id,
        "unit_id": order.unit_id,
        "service_id": order.service_id,
        "table_id": order.table_id,
        "author_kind": order.author.kind.value,
        "author_id": order.author.user_id,
        "placed_at": order.placed_at,
        "request_key": order.request_key,
        **status_to_row(order),
    }


def items_to_rows(order: Order) -> list[dict[str, Any]]:
    """Os itens do pedido → linhas de `order_items`, numeradas de 1."""
    return [
        {
            "order_id": order.id,
            "position": position,
            "product_id": item.product_id,
            "name": item.name,
            "unit_price": item.unit_price.amount,
            "quantity": item.quantity,
            "note": item.note,
        }
        for position, item in enumerate(order.items, start=1)
    ]


def rows_to_order(row: Row[Any], item_rows: Iterable[Row[Any]]) -> Order:
    """Linha de `orders` e as dos itens, já em ordem → `Order`."""
    return Order(
        id=OrderId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        service_id=TableServiceId(row.service_id),
        table_id=DiningTableId(row.table_id),
        author=OrderAuthor(AuthorKind(row.author_kind), row.author_id),
        items=tuple(
            OrderItem(
                product_id=ProductId(item.product_id),
                name=item.name,
                unit_price=Price(item.unit_price),
                quantity=item.quantity,
                note=item.note,
            )
            for item in item_rows
        ),
        placed_at=row.placed_at.astimezone(UTC),
        status=OrderStatus(row.status),
        last_change=(
            None
            if row.status_changed_at is None
            else StatusChange(row.status_changed_by, row.status_changed_at.astimezone(UTC))
        ),
        version=row.version,
        request_key=row.request_key,
    )
