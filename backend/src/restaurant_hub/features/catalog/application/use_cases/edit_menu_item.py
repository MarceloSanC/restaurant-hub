"""Use case: editar preço, descrição, ordem e presença de um produto no cardápio."""

from restaurant_hub.features.catalog.application.dtos.commands import EditMenuItemCommand
from restaurant_hub.features.catalog.application.dtos.results import (
    MenuItemResult,
    to_menu_item_result,
)
from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    ProductNotFoundError,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.value_objects.price import Price


class EditMenuItemUseCase:
    """Substitui os dados de cardápio do produto sobre a versão que o editor viu."""

    def __init__(
        self, products: ProductRepository, menu: MenuRepository, guard: AccessGuard
    ) -> None:
        self._products = products
        self._menu = menu
        self._guard = guard

    def execute(self, command: EditMenuItemCommand) -> MenuItemResult:
        """Grava os dados novos e devolve o item com a versão nova.

        Como na edição do cadastro, a versão é conferida aqui e de novo na gravação (L-MN2).
        Vale também para produto desativado: preparar o cardápio não o põe à venda.

        Raises:
            ProductNotFoundError: id inexistente no restaurante.
            MenuItemVersionConflictError: a versão gravada não é a esperada.
            InvalidPriceError, InvalidMenuDescriptionError, InvalidMenuPositionError: do domínio.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=command.tenant_id
        )
        product = self._products.find_by_id(command.tenant_id, command.product_id)
        if product is None:
            raise ProductNotFoundError(command.product_id)
        item = self._menu.find_item(command.tenant_id, command.product_id) or MenuItem(
            product_id=command.product_id, tenant_id=command.tenant_id
        )
        if item.version != command.expected_version:
            raise MenuItemVersionConflictError(command.expected_version, item.version)
        edited = item.edit(
            price=Price(command.price) if command.price is not None else None,
            description=command.description,
            position=command.position,
            on_menu=command.on_menu,
        )
        self._menu.save(edited)
        return to_menu_item_result(product, edited)
