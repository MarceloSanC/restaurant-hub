"""Dados comuns dos testes de domínio de ordering."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode

NOW = datetime(2026, 12, 28, 20, tzinfo=UTC)
CODE = "a" * 22


def table(**changes: object) -> DiningTable:
    values: dict[str, Any] = {
        "id": DiningTableId("m1"),
        "tenant_id": TenantId("t1"),
        "unit_id": UnitId("u1"),
        "name": "12",
        "code": TableCode(CODE),
    }
    return DiningTable(**{**values, **changes})


def service(**changes: object) -> TableService:
    values: dict[str, Any] = {
        "id": TableServiceId("s1"),
        "tenant_id": TenantId("t1"),
        "unit_id": UnitId("u1"),
        "table_id": DiningTableId("m1"),
        "opened_by": "ana",
        "opened_at": NOW,
    }
    return TableService(**{**values, **changes})


def item(**changes: object) -> OrderItem:
    values: dict[str, Any] = {
        "product_id": ProductId("p1"),
        "name": "Moqueca",
        "unit_price": Price(Decimal("89.90")),
        "quantity": 1,
    }
    return OrderItem(**{**values, **changes})


def order(**changes: object) -> Order:
    values: dict[str, Any] = {
        "id": OrderId("o1"),
        "tenant_id": TenantId("t1"),
        "unit_id": UnitId("u1"),
        "service_id": TableServiceId("s1"),
        "table_id": DiningTableId("m1"),
        "author": OrderAuthor.attendant("ana"),
        "items": (item(),),
        "placed_at": NOW,
    }
    return Order(**{**values, **changes})
