"""Adapter de saída: o `UnitTimezonePort` sobre a fachada da unidade de identity (ADR 4.1.0005).

Mora ao lado do guard porque a aresta timeclock → identity é uma só no `.importlinter`
(ADR 7.4.0002).
"""

from restaurant_hub.features.identity.application.facade import IdentityUnitFacade
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId


class LocalUnitTimezone:
    """O fuso da unidade, no mesmo processo."""

    def __init__(self, facade: IdentityUnitFacade) -> None:
        self._facade = facade

    def find_timezone(self, tenant_id: TenantId, unit_id: UnitId) -> str | None:
        return self._facade.timezone(tenant_id=tenant_id, unit_id=unit_id)
