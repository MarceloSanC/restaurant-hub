"""Fake in-memory de `UnitTimezoneReader`."""

from dataclasses import dataclass, field
from datetime import tzinfo
from zoneinfo import ZoneInfo

from restaurant_hub.features.pos.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


@dataclass
class InMemoryUnitTimezoneReader:
    """O fuso de cada unidade, pela chave IANA."""

    zones: dict[tuple[TenantId, UnitId], str] = field(default_factory=dict)

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        return ZoneInfo(self.zones[tenant_id, unit_id])


_conforms: UnitTimezoneReader = InMemoryUnitTimezoneReader()
