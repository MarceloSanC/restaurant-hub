"""Adapter de saída: o `RestaurantDirectory` de billing sobre a fachada de identity (L-RD1..3)."""

from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantEntry,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import (
    IdentityRestaurantFacade,
    RestaurantSize,
)


class LocalRestaurantDirectory:
    """Os restaurantes de identity, no vocabulário de billing."""

    def __init__(self, restaurants: IdentityRestaurantFacade) -> None:
        self._restaurants = restaurants

    def find_restaurant(self, tenant_id: TenantId) -> RestaurantEntry | None:
        """L-RD3."""
        found = self._restaurants.restaurant(tenant_id)
        return None if found is None else _to_entry(found)

    def list_restaurants(self) -> tuple[RestaurantEntry, ...]:
        """L-RD2 — a fachada não promete ordem; ela é imposta aqui."""
        entries = (_to_entry(found) for found in self._restaurants.restaurants())
        return tuple(sorted(entries, key=lambda entry: (entry.name, entry.tenant_id)))


def _to_entry(found: RestaurantSize) -> RestaurantEntry:
    return RestaurantEntry(TenantId(found.restaurant_id), found.name, found.unit_count)
