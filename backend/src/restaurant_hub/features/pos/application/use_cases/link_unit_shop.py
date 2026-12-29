"""Use case: ligar a unidade a uma loja do PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.commands import LinkUnitShopCommand
from restaurant_hub.features.pos.application.dtos.results import (
    ShopLinkResult,
    to_shop_link_result,
)
from restaurant_hub.features.pos.application.errors import (
    PosConnectionMissingError,
    SalesFeedShopNotFoundError,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import SalesFeed
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLink,
    ShopLinkRepository,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class LinkUnitShopUseCase:
    """Liga a unidade à loja, depois de achá-la na conta do restaurante."""

    def __init__(
        self,
        credentials: PosCredentialRepository,
        links: ShopLinkRepository,
        feed: SalesFeed,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._credentials = credentials
        self._links = links
        self._feed = feed
        self._clock = clock
        self._guard = guard

    def execute(self, command: LinkUnitShopCommand) -> ShopLinkResult:
        """Grava a ligação, no lugar da anterior da unidade.

        Raises:
            PosConnectionMissingError: não há chaves gravadas.
            SalesFeedShopNotFoundError: a loja não existe na conta.
            ShopAlreadyLinkedError: a loja é de outra unidade.
            SalesFeedError: o PDV recusou as chaves ou não respondeu.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_POS_CONNECTION,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        credentials = self._credentials.find_credentials(command.tenant_id)
        if credentials is None:
            raise PosConnectionMissingError
        shops = {shop.shop_id: shop for shop in self._feed.list_shops(credentials)}
        shop = shops.get(command.shop_id)
        if shop is None:
            raise SalesFeedShopNotFoundError
        link = ShopLink(
            unit_id=command.unit_id,
            shop_id=shop.shop_id,
            shop_name=shop.name,
            linked_by=scope.user_id,
            linked_at=self._clock.now(),
        )
        self._links.save(command.tenant_id, link)
        return to_shop_link_result(link)
