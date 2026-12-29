"""Fake in-memory do `CourierRepository`, sob as mesmas leis L-CO* do adapter Postgres."""

from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    TenantId,
    UnitId,
)


class InMemoryCourierRepository:
    """Entregadores num dicionário por id."""

    def __init__(self) -> None:
        self._couriers: dict[CourierId, Courier] = {}
        self._keys: dict[tuple[TenantId, UnitId, str], CourierId] = {}

    def add(self, courier: Courier, request_key: str | None = None) -> Courier:
        if request_key is not None:
            address = (courier.tenant_id, courier.unit_id, request_key)
            if address in self._keys:
                return self._couriers[self._keys[address]]
            self._keys[address] = courier.id
        self._couriers[courier.id] = courier
        return courier

    def update(self, courier: Courier) -> None:
        stored = self.find_by_id(courier.tenant_id, courier.unit_id, courier.id)
        if stored is None:
            raise CourierNotFoundError(courier.id)
        if stored.version != courier.version - 1:
            raise CourierVersionConflictError(courier.version - 1, stored.version)
        self._couriers[courier.id] = courier

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, courier_id: CourierId
    ) -> Courier | None:
        found = self._couriers.get(courier_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            return None
        return found

    def list_by_unit(
        self, tenant_id: TenantId, unit_id: UnitId, *, include_inactive: bool
    ) -> tuple[Courier, ...]:
        found = [
            c
            for c in self._couriers.values()
            if (c.tenant_id, c.unit_id) == (tenant_id, unit_id) and (include_inactive or c.active)
        ]
        return tuple(sorted(found, key=lambda c: (c.name, c.id)))


_conforms: CourierRepository = InMemoryCourierRepository()
