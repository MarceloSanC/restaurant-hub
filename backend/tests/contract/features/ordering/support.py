"""Dados comuns das leis de ordering."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.contract.features.ordering.conftest import World

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
M1, S1, O1 = DiningTableId("m1"), TableServiceId("s1"), OrderId("o1")
NOW = datetime(2026, 12, 28, 20, 30, 15, 123456, tzinfo=UTC)

WATER = OrderItem(ProductId("p9"), "Água", Price(Decimal("5.00")), 2)
MOQUECA = OrderItem(ProductId("p1"), "Moqueca", Price(Decimal("89.90")), 1, "sem coentro")


def table(
    id_: str, name: str | None = None, *, tenant: TenantId = T1, unit: UnitId = U1
) -> DiningTable:
    code = TableCode(f"code-{tenant}-{unit}-{id_}-".ljust(22, "x"))
    return DiningTable(DiningTableId(id_), tenant, unit, name or f"Mesa {id_}", code)


def open_service(
    world: World,
    id_: str = "s1",
    table_id: str = "m1",
    *,
    tenant: TenantId = T1,
    unit: UnitId = U1,
) -> TableService:
    return world.services.open(
        tenant,
        unit,
        DiningTableId(table_id),
        lambda mesa: mesa.open_service(TableServiceId(id_), by="ana", at=NOW),
    )


def close_service(world: World, id_: str = "s1") -> TableService:
    return world.services.close(
        T1,
        U1,
        TableServiceId(id_),
        lambda service, pending: service.close(by="bia", at=NOW, pending_orders=pending),
    )


def place(  # noqa: PLR0913 — o endereço do atendimento e o que varia no pedido
    world: World,
    id_: str = "o1",
    service_id: str = "s1",
    *,
    minute: int = 0,
    author: OrderAuthor | None = None,
    items: tuple[OrderItem, ...] = (WATER,),
    tenant: TenantId = T1,
    unit: UnitId = U1,
    request_key: str | None = None,
    to_till: bool = False,
) -> Order:
    return world.orders.place(
        tenant,
        unit,
        TableServiceId(service_id),
        lambda service: service.place_order(
            OrderId(id_),
            author=author or OrderAuthor.attendant("ana"),
            items=items,
            at=NOW + timedelta(minutes=minute),
            request_key=request_key,
        ),
        to_till=to_till,
    )


def advance(world: World, order: Order, *targets: OrderStatus) -> Order:
    for target in targets:
        order = order.move_to(target, by="caio", at=NOW)
        world.orders.update_status(order)
    return order


def snapshot(order: Order | None) -> tuple[object, ...]:
    """Todos os campos: `Order` se compara só pelo id."""
    assert order is not None
    return (
        *(order.id, order.tenant_id, order.unit_id, order.service_id, order.table_id),
        *(order.author, order.items, order.placed_at, order.status, order.last_change),
        *(order.version, order.request_key),
    )
