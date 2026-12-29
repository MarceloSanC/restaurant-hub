"""Use case: definir o ponto de reposição de um insumo na unidade (Stage 9.7)."""

from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ReorderPointResult,
    SetReorderPointCommand,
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
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class SetReorderPointUseCase:
    """Grava o ponto, no lugar do que havia. Definir um ponto não envia aviso (ADR 9.7.0001 §2)."""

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

    def execute(self, command: SetReorderPointCommand) -> ReorderPointResult:
        """Grava e devolve o ponto com o saldo de agora: ele já pode ter sido atingido.

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante.
            InvalidQuantityError: negativa, não numérica ou com casas demais para a medida.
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
        address = StockAddress(command.tenant_id, command.unit_id, ingredient.id)
        point = ReorderPoint(address, Quantity(command.quantity, ingredient.measure))
        self._points.save(point)
        last = self._entries.list_entries(address, before=None, limit=1)
        return to_reorder_point_result(
            ingredient, point, last[0].balance_after if last else Decimal(0)
        )
