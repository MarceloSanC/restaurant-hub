"""Use case: as lojas da conta do PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.queries import ListPosShopsQuery
from restaurant_hub.features.pos.application.dtos.results import (
    PosShopResult,
    to_pos_shop_result,
)
from restaurant_hub.features.pos.application.errors import PosConnectionMissingError
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import SalesFeed


class ListPosShopsUseCase:
    """Lê as lojas no PDV, para o dono escolher a de cada unidade."""

    def __init__(
        self, credentials: PosCredentialRepository, feed: SalesFeed, guard: AccessGuard
    ) -> None:
        self._credentials = credentials
        self._feed = feed
        self._guard = guard

    def execute(self, query: ListPosShopsQuery) -> tuple[PosShopResult, ...]:
        """As lojas, na ordem do PDV.

        Raises:
            PosConnectionMissingError: não há chaves gravadas.
            SalesFeedError: o PDV recusou as chaves ou não respondeu.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_POS_CONNECTION, tenant_id=query.tenant_id
        )
        credentials = self._credentials.find_credentials(query.tenant_id)
        if credentials is None:
            raise PosConnectionMissingError
        return tuple(to_pos_shop_result(shop) for shop in self._feed.list_shops(credentials))
