"""Fake in-memory do `DeliveryRepository`, sob as mesmas leis L-DE* do adapter Postgres."""

import dataclasses
from collections.abc import Collection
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
        self._keys: dict[tuple[TenantId, UnitId, str], DeliveryId] = {}

    def add(self, delivery: Delivery, request_key: str | None = None) -> Delivery:
        if request_key is not None:
            address = (delivery.tenant_id, delivery.unit_id, request_key)
            if address in self._keys:
                return self._deliveries[self._keys[address]]
            self._keys[address] = delivery.id
        self._deliveries[delivery.id] = delivery
        return delivery

    def check(self, delivery: Delivery) -> None:
        """A recusa de `update`, sem gravar: o fake de saídas a confere antes de gravar tudo."""
        stored = self.find_by_id(delivery.tenant_id, delivery.unit_id, delivery.id)
        if stored is None:
            raise DeliveryNotFoundError(delivery.id)
        if stored.version != delivery.version - 1:
            raise DeliveryVersionConflictError(delivery.version - 1, stored.version)

    def update(self, delivery: Delivery) -> None:
        self.check(delivery)
        self._deliveries[delivery.id] = delivery

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_id: DeliveryId
    ) -> Delivery | None:
        found = self._deliveries.get(delivery_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            return None
        return found

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_ids: Collection[DeliveryId]
    ) -> tuple[Delivery, ...]:
        found = (self.find_by_id(tenant_id, unit_id, item) for item in set(delivery_ids))
        return tuple(delivery for delivery in found if delivery is not None)

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[Delivery, ...]:
        found = [
            d
            for d in self._deliveries.values()
            if (d.tenant_id, d.unit_id) == (tenant_id, unit_id) and start <= d.created_at < end
        ]
        return tuple(sorted(found, key=lambda d: (d.created_at, d.id)))

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[Delivery, ...], int]:
        found = sorted(
            (
                d
                for d in self._deliveries.values()
                if (d.tenant_id, d.unit_id) == (tenant_id, unit_id)
                and d.created_at < before
                and not d.status.is_finished
            ),
            key=lambda d: (d.created_at, d.id),
        )
        return tuple(found[-limit:]), len(found)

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
