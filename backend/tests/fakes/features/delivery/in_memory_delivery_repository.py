"""Fake in-memory do `DeliveryRepository`, sob as mesmas leis L-DE* do adapter Postgres."""

import dataclasses
from datetime import datetime

from restaurant_hub.features.delivery.application.errors import (
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    TenantId,
    UnitId,
)


class InMemoryDeliveryRepository:
    """Entregas num dicionário por id."""

    def __init__(self) -> None:
        self._deliveries: dict[DeliveryId, Delivery] = {}

    def add(self, delivery: Delivery) -> None:
        self._deliveries[delivery.id] = delivery

    def update(self, delivery: Delivery) -> None:
        stored = self.find_by_id(delivery.tenant_id, delivery.unit_id, delivery.id)
        if stored is None:
            raise DeliveryNotFoundError(delivery.id)
        if stored.version != delivery.version - 1:
            raise DeliveryVersionConflictError(delivery.version - 1, stored.version)
        self._deliveries[delivery.id] = delivery

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_id: DeliveryId
    ) -> Delivery | None:
        found = self._deliveries.get(delivery_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            return None
        return found

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[Delivery, ...]:
        found = [
            d
            for d in self._deliveries.values()
            if (d.tenant_id, d.unit_id) == (tenant_id, unit_id) and start <= d.created_at < end
        ]
        return tuple(sorted(found, key=lambda d: (d.created_at, d.id)))

    def erase_customer_data(self, created_until: datetime) -> int:
        expired = [
            d
            for d in self._deliveries.values()
            if d.created_at <= created_until and d.customer is not None
        ]
        for delivery in expired:
            self._deliveries[delivery.id] = dataclasses.replace(
                delivery, customer=None, note=None, version=delivery.version + 1
            )
        return len(expired)


_conforms: DeliveryRepository = InMemoryDeliveryRepository()
