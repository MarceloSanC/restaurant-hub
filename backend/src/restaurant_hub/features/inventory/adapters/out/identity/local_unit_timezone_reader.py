"""Adapter de saída: o `UnitTimezoneReader` sobre a `IdentityUnitFacade` (ADR 4.1.0005)."""

from datetime import tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from restaurant_hub.features.identity.application.facade import IdentityUnitFacade
from restaurant_hub.features.inventory.application.errors import UnitTimezoneUnavailableError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class LocalUnitTimezoneReader:
    """Lê a chave IANA em identity e a resolve na base de fusos deste processo."""

    def __init__(self, units: IdentityUnitFacade) -> None:
        self._units = units

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        """O fuso da unidade.

        Raises:
            UnitTimezoneUnavailableError: a unidade não existe no restaurante, ou a chave dela
                não está na base deste processo (que pode ser outra versão).
        """
        key = self._units.timezone(tenant_id=tenant_id, unit_id=unit_id)
        if key is None:
            raise UnitTimezoneUnavailableError(unit_id)
        try:
            return ZoneInfo(key)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise UnitTimezoneUnavailableError(unit_id) from error
