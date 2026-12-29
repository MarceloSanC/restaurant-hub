"""Fake do `UnitTimezoneReader`: o fuso de cada unidade num dicionário."""

from datetime import tzinfo

from restaurant_hub.features.inventory.application.errors import UnitTimezoneUnavailableError
from restaurant_hub.features.inventory.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class InMemoryUnitTimezones:
    """Os fusos dados na construção; unidade fora deles não tem fuso."""

    def __init__(self, zones: dict[tuple[str, str], tzinfo] | None = None) -> None:
        self.zones = zones or {}

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        zone = self.zones.get((tenant_id, unit_id))
        if zone is None:
            raise UnitTimezoneUnavailableError(unit_id)
        return zone


_conforms: UnitTimezoneReader = InMemoryUnitTimezones()
