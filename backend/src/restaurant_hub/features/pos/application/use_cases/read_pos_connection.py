"""Use case: a situação da ligação com o PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.queries import ReadPosConnectionQuery
from restaurant_hub.features.pos.application.dtos.results import (
    PosConnectionResult,
    to_shop_link_result,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)


class ReadPosConnectionUseCase:
    """Diz se há chaves, desde quando, e que loja é cada unidade. Não abre as chaves."""

    def __init__(
        self,
        credentials: PosCredentialRepository,
        links: ShopLinkRepository,
        guard: AccessGuard,
    ) -> None:
        self._credentials = credentials
        self._links = links
        self._guard = guard

    def execute(self, query: ReadPosConnectionQuery) -> PosConnectionResult:
        """Lê a situação, sem falar com o PDV."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_POS_CONNECTION, tenant_id=query.tenant_id
        )
        links = self._links.list_links(query.tenant_id)
        return PosConnectionResult(
            saved_at=self._credentials.find_saved_at(query.tenant_id),
            links=tuple(to_shop_link_result(link) for link in links),
        )
