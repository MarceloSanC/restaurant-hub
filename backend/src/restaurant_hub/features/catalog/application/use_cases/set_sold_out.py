"""Use case: marcar ou desmarcar um produto como esgotado numa unidade."""

from restaurant_hub.features.catalog.application.dtos.commands import SetSoldOutCommand
from restaurant_hub.features.catalog.application.errors import ProductNotFoundError
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_OPERATE_MENU,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)


class SetSoldOutUseCase:
    """Diz se o produto está esgotado na unidade; as outras unidades não mudam."""

    def __init__(
        self, products: ProductRepository, menu: MenuRepository, guard: AccessGuard
    ) -> None:
        self._products = products
        self._menu = menu
        self._guard = guard

    def execute(self, command: SetSoldOutCommand) -> None:
        """Grava o estado pedido, sem versão: repetir ou chegar por último não perde nada.

        Raises:
            ProductNotFoundError: id inexistente no restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_MENU,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        if self._products.find_by_id(command.tenant_id, command.product_id) is None:
            raise ProductNotFoundError(command.product_id)
        self._menu.set_sold_out(
            command.tenant_id, command.unit_id, command.product_id, sold_out=command.sold_out
        )
