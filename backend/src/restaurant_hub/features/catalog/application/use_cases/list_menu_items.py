"""Use case: listar os dados de cardápio dos produtos, para quem os edita."""

from restaurant_hub.features.catalog.application.dtos.queries import ListMenuItemsQuery
from restaurant_hub.features.catalog.application.dtos.results import (
    MenuItemPageResult,
    to_menu_item_result,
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


class ListMenuItemsUseCase:
    """Todos os produtos, inclusive os que ainda não estão no cardápio, na ordem do cadastro."""

    def __init__(
        self, products: ProductRepository, menu: MenuRepository, guard: AccessGuard
    ) -> None:
        self._products = products
        self._menu = menu
        self._guard = guard

    def execute(self, query: ListMenuItemsQuery) -> MenuItemPageResult:
        """A página pedida; o produto sem item gravado vem com os valores iniciais, versão 0."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=query.tenant_id
        )
        # Um a mais, para dizer se há outra página sem contar tudo.
        found = self._products.list_by_tenant(
            query.tenant_id,
            include_inactive=query.include_inactive,
            limit=query.limit + 1,
            offset=query.offset,
        )
        page = found[: query.limit]
        items = {
            item.product_id: item
            for item in self._menu.list_items(
                query.tenant_id, frozenset(product.id for product in page)
            )
        }
        return MenuItemPageResult(
            items=tuple(
                to_menu_item_result(
                    product,
                    items.get(product.id)
                    or MenuItem(product_id=product.id, tenant_id=query.tenant_id),
                )
                for product in page
            ),
            has_more=len(found) > query.limit,
        )
