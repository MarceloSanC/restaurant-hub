"""Use case: os insumos com ponto de reposição na unidade, e o que falta (Stage 9.7)."""

from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ListReorderPointsQuery,
    ReorderPointResult,
    to_reorder_point_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.reorder_point_repository import (
    ReorderPointRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)


class ListReorderPointsUseCase:
    """Cada insumo com ponto e o saldo dele; insumo sem ponto não aparece."""

    def __init__(
        self,
        points: ReorderPointRepository,
        ingredients: IngredientRepository,
        entries: StockEntryRepository,
        guard: AccessGuard,
    ) -> None:
        self._points = points
        self._ingredients = ingredients
        self._entries = entries
        self._guard = guard

    def execute(self, query: ListReorderPointsQuery) -> tuple[ReorderPointResult, ...]:
        """Na ordem do cadastro (L-IN3); com `only_reached`, só no ponto ou abaixo dele."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        points = {
            point.address.ingredient_id: point
            for point in self._points.list_by_unit(query.tenant_id, query.unit_id)
        }
        balances = self._entries.list_balances(query.tenant_id, query.unit_id)
        results = (
            to_reorder_point_result(
                ingredient, points[ingredient.id], balances.get(ingredient.id, Decimal(0))
            )
            for ingredient in self._ingredients.list_all(query.tenant_id)
            if ingredient.id in points
        )
        return tuple(result for result in results if result.reached or not query.only_reached)
