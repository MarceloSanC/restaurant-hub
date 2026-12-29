"""Adapter de saída: o `AlertAudienceDirectory` de inventory sobre a fachada de identity.

Pelo par já nomeado no contrato `bc-independence`, o mesmo do `LocalAccessGuard`. As leis L-AA1 a
L-AA3 são cumpridas por identity, dono da conta e da unidade; daqui sai a permissão que conta como
"alcança o estoque". Sem `try/except`: a falha sobe crua.
"""

from restaurant_hub.features.identity.application.facade import IdentityAudienceFacade
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
)
from restaurant_hub.features.inventory.application.ports.out.alert_audience_directory import (
    AlertAudience,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class LocalAlertAudienceDirectory:
    """Implementação in-process do `AlertAudienceDirectory`."""

    def __init__(self, identity: IdentityAudienceFacade) -> None:
        self._identity = identity

    def audience_of(
        self, tenant_id: TenantId, unit_id: UnitId, user_ids: frozenset[str]
    ) -> AlertAudience | None:
        found = self._identity.unit_audience(
            tenant_id=tenant_id,
            unit_id=unit_id,
            permission=PERMISSION_MANAGE_STOCK,
            user_ids=user_ids,
        )
        return None if found is None else AlertAudience(found.unit_name, found.emails)
