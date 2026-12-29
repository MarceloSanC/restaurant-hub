"""Adapter de saída: o fuso da unidade pela fachada de identity (ADR 4.1.0005)."""

from datetime import tzinfo
from zoneinfo import ZoneInfo

from restaurant_hub.features.identity.application.facade import IdentityUnitFacade
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class LocalUnitTimezoneReader:
    """Implementa `UnitTimezoneReader` em processo."""

    def __init__(self, units: IdentityUnitFacade) -> None:
        self._units = units

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        """O `ZoneInfo` da chave IANA; a que a base não tem é `ZoneInfoNotFoundError`."""
        key = self._units.timezone(tenant_id=tenant_id, unit_id=unit_id)
        if key is None:
            raise LookupError("a unidade autorizada não tem fuso")
        return ZoneInfo(key)
