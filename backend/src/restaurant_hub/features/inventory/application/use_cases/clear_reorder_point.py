"""Use case: tirar o ponto de reposição de um insumo na unidade (Stage 9.7)."""

from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ClearReorderPointCommand,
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
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class ClearReorderPointUseCase:
    """Sem ponto, o insumo sai da lista e não gera aviso. Repetir não é erro."""

    def __init__(
        self,
        points: ReorderPointRepository,
        ingredients: IngredientRepository,
        guard: AccessGuard,
    ) -> None:
        self._points = points
        self._ingredients = ingredients
        self._guard = guard

    def execute(self, command: ClearReorderPointCommand) -> None:
        """Tira o ponto.

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        ingredient = existing_ingredient(
            self._ingredients, command.tenant_id, command.ingredient_id
        )
        self._points.delete(StockAddress(command.tenant_id, command.unit_id, ingredient.id))
