"""Adapter Postgres de `OrderRepository` — L-OR1 a L-OR8 (ADR 11.2.0001)."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy import ColumnElement, Connection, Engine, Row, select

from restaurant_hub.features.ordering.adapters.out.postgres import mappers
from restaurant_hub.features.ordering.adapters.out.postgres.locked_rows import locked_service
from restaurant_hub.features.ordering.adapters.out.postgres.tables import (
    order_items,
    orders,
    till_submissions,
)
from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    OrderVersionConflictError,
)
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import PENDING_STATUSES


class PostgresOrderRepository:
    """Implementação PostgreSQL do port `OrderRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def place(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService], Order],
        *,
        to_till: bool = False,
    ) -> Order:
        """L-OR1 e L-OR6 — o atendimento travado, entre a decisão e o `INSERT`.

        Ele não se encerra nesse meio-tempo, e dois envios iguais entram um de cada vez. O envio
        ao caixa entra na mesma transação (L-OR7).
        """
        with self._engine.begin() as connection:
            order = decide(locked_service(connection, tenant_id, unit_id, service_id))
            if order.request_key is not None:
                repeated = _read(
                    connection, _sent_as(tenant_id, unit_id, service_id, order.request_key)
                )
                if repeated:
                    return repeated[0]
            connection.execute(orders.insert().values(mappers.order_to_row(order)))
            connection.execute(order_items.insert(), mappers.items_to_rows(order))
            if to_till:
                submission = mappers.submission_to_row(TillSubmission.of(order))
                connection.execute(till_submissions.insert().values(submission))
        return order

    def update_status(self, order: Order) -> None:
        """L-OR3 — a versão no `WHERE`: a segunda mudança não acha a linha que viu."""
        address = _at(order.tenant_id, order.unit_id, orders.c.id == order.id)
        expected_version = order.version - 1
        with self._engine.begin() as connection:
            written = connection.execute(
                orders.update()
                .where(*address, orders.c.version == expected_version)
                .values(mappers.status_to_row(order))
            )
            if written.rowcount == 1:
                return
            current_version = connection.execute(
                select(orders.c.version).where(*address)
            ).scalar_one_or_none()
        if current_version is None:
            raise OrderNotFoundError(order.id)
        raise OrderVersionConflictError(expected_version, current_version)

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId) -> Order | None:
        """L-OR2 e L-OR4."""
        found = self._select(_at(tenant_id, unit_id, orders.c.id == order_id))
        return found[0] if found else None

    def find_by_request_key(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId, request_key: str
    ) -> Order | None:
        """L-OR4 e L-OR6."""
        found = self._select(_sent_as(tenant_id, unit_id, service_id, request_key))
        return found[0] if found else None

    def list_by_service(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> tuple[Order, ...]:
        """L-OR5."""
        return self._select(_at(tenant_id, unit_id, orders.c.service_id == service_id))

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: frozenset[OrderId]
    ) -> tuple[Order, ...]:
        """L-OR8."""
        return self._select(_at(tenant_id, unit_id, orders.c.id.in_(order_ids)))

    def list_pending(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[Order, ...]:
        """L-OR5 — pelo índice parcial dos pendentes."""
        pending = orders.c.status.in_([status.value for status in PENDING_STATUSES])
        return self._select(_at(tenant_id, unit_id, pending))

    def _select(self, where: tuple[ColumnElement[bool], ...]) -> tuple[Order, ...]:
        with self._engine.connect() as connection:
            return _read(connection, where)


def _at(
    tenant_id: TenantId, unit_id: UnitId, condition: ColumnElement[bool]
) -> tuple[ColumnElement[bool], ...]:
    return orders.c.tenant_id == tenant_id, orders.c.unit_id == unit_id, condition


def _sent_as(
    tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId, request_key: str
) -> tuple[ColumnElement[bool], ...]:
    """O pedido que esta chave de envio criou no atendimento."""
    sent = orders.c.request_key == request_key
    return *_at(tenant_id, unit_id, orders.c.service_id == service_id), sent


def _read(connection: Connection, where: tuple[ColumnElement[bool], ...]) -> tuple[Order, ...]:
    """Os pedidos e, numa segunda consulta, os itens deles: item gravado não muda."""
    rows = connection.execute(
        select(orders).where(*where).order_by(orders.c.placed_at, orders.c.id.collate("C"))
    ).all()
    items = _items_of(connection, [row.id for row in rows])
    return tuple(mappers.rows_to_order(row, items[row.id]) for row in rows)


def _items_of(connection: Connection, order_ids: list[str]) -> dict[str, list[Row[Any]]]:
    """Os itens por pedido, na ordem em que entraram."""
    items: dict[str, list[Row[Any]]] = defaultdict(list)
    if order_ids:
        for row in connection.execute(
            select(order_items)
            .where(order_items.c.order_id.in_(order_ids))
            .order_by(order_items.c.order_id, order_items.c.position)
        ):
            items[row.order_id].append(row)
    return items
