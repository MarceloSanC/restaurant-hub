"""Fake in-memory do `PosOrderReader`: os pedidos do PDV da unidade."""

from dataclasses import dataclass, field
from datetime import datetime, tzinfo

from restaurant_hub.features.delivery.application.ports.out.pos_order_reader import (
    PosOrder,
    PosOrderReader,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId


@dataclass
class InMemoryPosOrders:
    """Devolve os pedidos do intervalo; com `failure`, o PDV está fora do ar."""

    orders: list[PosOrder] = field(default_factory=list)
    failure: Exception | None = None

    def list_orders(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[PosOrder, ...]:
        if self.failure is not None:
            raise self.failure
        return tuple(order for order in self.orders if start <= order.ordered_at < end)


_conforms: PosOrderReader = InMemoryPosOrders()
