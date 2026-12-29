"""Fake in-memory do `PosOrderRepository`, sob as mesmas leis L-PO* do adapter Postgres."""

from collections.abc import Callable, Collection, Sequence

from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    ArrivedOrder,
    ImportOutcome,
    PosOrderRepository,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)
from tests.fakes.features.delivery.in_memory_delivery_run_repository import (
    InMemoryDeliveryRunRepository,
)

type _Key = tuple[TenantId, UnitId, str]


class InMemoryPosOrderRepository:
    """O pedido e a entrega que ele virou, sobre os fakes de entrega e de saída."""

    def __init__(
        self, deliveries: InMemoryDeliveryRepository, runs: InMemoryDeliveryRunRepository
    ) -> None:
        self._deliveries = deliveries
        self._runs = runs
        self._links: dict[_Key, DeliveryId] = {}
        self._seen: set[_Key] = set()

    def list_known(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: Collection[str]
    ) -> frozenset[str]:
        return frozenset(i for i in order_ids if (tenant_id, unit_id, i) in self._links)

    def apply_import(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        arrived: Sequence[ArrivedOrder],
        cancelled_order_ids: Collection[str],
        cancel: Callable[[Delivery], Delivery | None],
    ) -> ImportOutcome:
        # `cancel` é chamado antes de qualquer gravação: se levantar, nada mudou (L-PO2).
        closed: dict[_Key, Delivery] = {}
        seen: set[_Key] = set()
        untouched: list[Delivery] = []
        for order_id in cancelled_order_ids:
            key = (tenant_id, unit_id, order_id)
            if key not in self._links:
                continue
            delivery = self._deliveries.find_by_id(tenant_id, unit_id, self._links[key])
            assert delivery is not None
            seen.add(key)
            changed = None if key in self._seen else cancel(delivery)
            if changed is None:
                untouched.append(delivery)
            else:
                closed[key] = changed
        imported: list[Delivery] = []
        for item in arrived:
            key = (tenant_id, unit_id, item.order_id)
            if key not in self._links:
                self._links[key] = item.delivery.id
                self._deliveries.add(item.delivery)
                imported.append(item.delivery)
        for changed in closed.values():
            self._runs.close_delivery(changed, _settled_by(changed))
        self._seen |= seen
        return ImportOutcome(tuple(imported), tuple(closed.values()), tuple(untouched))


def _settled_by(ended: Delivery) -> Callable[[DeliveryRun], DeliveryRun]:
    return lambda run: run.record(ended, SettledBy.TEAM)


_deliveries = InMemoryDeliveryRepository()
_conforms: PosOrderRepository = InMemoryPosOrderRepository(
    _deliveries, InMemoryDeliveryRunRepository(_deliveries)
)
