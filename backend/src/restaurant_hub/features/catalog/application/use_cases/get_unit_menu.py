"""Use case: ver o cardápio de uma unidade, como a equipe dela o vê."""

from restaurant_hub.features.catalog.application.dtos.queries import GetUnitMenuQuery
from restaurant_hub.features.catalog.application.dtos.results import (
    UnitMenuResult,
    to_unit_menu_result,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_OPERATE_MENU,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.domain.services.menu import build_menu


class GetUnitMenuUseCase:
    """O que está à venda na unidade, agrupado, com o esgotado marcado."""

    def __init__(self, menu: MenuRepository, guard: AccessGuard) -> None:
        self._menu = menu
        self._guard = guard

    def execute(self, query: GetUnitMenuQuery) -> UnitMenuResult:
        """O cardápio, na ordem de exibição (`build_menu`)."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_OPERATE_MENU,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        return to_unit_menu_result(
            build_menu(self._menu.list_lines(query.tenant_id, query.unit_id))
        )
