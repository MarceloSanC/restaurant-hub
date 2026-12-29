"""Use case: desfazer a ligação da unidade com a loja do PDV (Stage 10.3)."""

from restaurant_hub.features.pos.application.dtos.commands import UnlinkUnitShopCommand
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)


class UnlinkUnitShopUseCase:
    """Desfaz a ligação; a venda já gravada fica."""

    def __init__(self, links: ShopLinkRepository, guard: AccessGuard) -> None:
        self._links = links
        self._guard = guard

    def execute(self, command: UnlinkUnitShopCommand) -> None:
        """Desfaz a ligação, se houver."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_POS_CONNECTION,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        self._links.delete(command.tenant_id, command.unit_id)
