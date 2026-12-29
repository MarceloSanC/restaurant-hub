"""Adapter de saída: o `AuthorNames` de inventory sobre a fachada de identity (issue #437).

Pelo par já nomeado no contrato `bc-independence`, o mesmo do `LocalAccessGuard`. As leis L-AN1 e
L-AN2 são cumpridas por identity, dono da conta. Sem `try/except`: a falha sobe crua.
"""

from collections.abc import Mapping

from restaurant_hub.features.identity.application.facade import IdentityAccountNameFacade
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId


class LocalAuthorNames:
    """Implementação in-process do `AuthorNames`."""

    def __init__(self, identity: IdentityAccountNameFacade) -> None:
        self._identity = identity

    def names_of(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        return self._identity.account_names(tenant_id=tenant_id, user_ids=user_ids)
