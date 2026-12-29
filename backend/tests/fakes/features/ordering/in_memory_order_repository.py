"""Fake in-memory de `OrderRepository`; obedece L-OR1 a L-OR8 (suíte de contrato)."""

import dataclasses
from collections.abc import Callable

from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    OrderVersionConflictError,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import (
    OrderRepository,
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
from tests.fakes.features.ordering.in_memory_store import InMemoryStore


class InMemoryOrderRepository:
    """Pedidos em memória."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def place(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService], Order],
        *,
        to_till: bool = False,
    ) -> Order:
        order = decide(self._store.service(tenant_id, unit_id, service_id))
        if order.request_key is not None:
            repeated = self.find_by_request_key(tenant_id, unit_id, service_id, order.request_key)
            if repeated is not None:
                return repeated
        self._store.orders[order.id] = order
        if to_till:
            self._store.submissions[order.id] = TillSubmission.of(order)
        return order

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId) -> Order | None:
        return next((o for o in self._of(tenant_id, unit_id) if o.id == order_id), None)

    def find_by_request_key(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId, request_key: str
    ) -> Order | None:
        mine = self.list_by_service(tenant_id, unit_id, service_id)
        return next((o for o in mine if o.request_key == request_key), None)

    def update_status(self, order: Order) -> None:
        stored = self.find_by_id(order.tenant_id, order.unit_id, order.id)
        if stored is None:
            raise OrderNotFoundError(order.id)
        if stored.version != order.version - 1:
            raise OrderVersionConflictError(order.version - 1, stored.version)
        self._store.orders[order.id] = dataclasses.replace(
            stored, status=order.status, last_change=order.last_change, version=order.version
        )

    def list_by_service(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> tuple[Order, ...]:
        return tuple(o for o in self._of(tenant_id, unit_id) if o.service_id == service_id)

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: frozenset[OrderId]
    ) -> tuple[Order, ...]:
        return tuple(o for o in self._of(tenant_id, unit_id) if o.id in order_ids)

    def list_pending(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[Order, ...]:
        return tuple(o for o in self._of(tenant_id, unit_id) if o.status.is_pending)

    def _of(self, tenant_id: TenantId, unit_id: UnitId) -> list[Order]:
        mine = [
            o
            for o in self._store.orders.values()
            if (o.tenant_id, o.unit_id) == (tenant_id, unit_id)
        ]
        return sorted(mine, key=lambda o: (o.placed_at, o.id))


_conforms: OrderRepository = InMemoryOrderRepository(InMemoryStore())
