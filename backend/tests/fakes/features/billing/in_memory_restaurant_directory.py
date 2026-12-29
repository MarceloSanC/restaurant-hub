"""Fake in-memory do `RestaurantDirectory` (L-RD1 a L-RD3)."""

from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
    RestaurantEntry,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class InMemoryRestaurantDirectory:
    """Os restaurantes dados; `calls` registra cada leitura."""

    def __init__(self, *entries: RestaurantEntry) -> None:
        self._entries = {entry.tenant_id: entry for entry in entries}
        self.calls: list[str] = []

    def find_restaurant(self, tenant_id: TenantId) -> RestaurantEntry | None:
        self.calls.append("find_restaurant")
        return self._entries.get(tenant_id)

    def list_restaurants(self) -> tuple[RestaurantEntry, ...]:
        self.calls.append("list_restaurants")
        return tuple(sorted(self._entries.values(), key=lambda e: (e.name, e.tenant_id)))


_conforms: RestaurantDirectory = InMemoryRestaurantDirectory()
