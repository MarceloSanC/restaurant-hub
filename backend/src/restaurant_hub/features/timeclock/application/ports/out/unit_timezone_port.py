"""Port de saída: o fuso da unidade, que é de identity (ADR 4.1.0005)."""

from typing import Protocol

from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId


class UnitTimezonePort(Protocol):
    """O fuso com que a escala vira instante."""

    def find_timezone(self, tenant_id: TenantId, unit_id: UnitId) -> str | None:
        """A chave IANA, ou `None` se a unidade não existe no restaurante."""
        ...
