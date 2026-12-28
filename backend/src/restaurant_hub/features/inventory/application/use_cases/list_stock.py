"""Use case: o estoque de uma unidade (Stage 9.2)."""

from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.queries import ListStockQuery
from restaurant_hub.features.inventory.application.dtos.results import (
    StockItemResult,
    to_stock_item_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)


class ListStockUseCase:
    """Todo insumo do restaurante com o saldo na unidade; sem lançamento, zero."""

    def __init__(
        self, ingredients: IngredientRepository, entries: StockEntryRepository, guard: AccessGuard
    ) -> None:
        self._ingredients = ingredients
        self._entries = entries
        self._guard = guard

    def execute(self, query: ListStockQuery) -> tuple[StockItemResult, ...]:
        """Os insumos na ordem do cadastro (L-IN3), cada um com o saldo."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        # Duas leituras sem snapshot comum: insumo criado entre elas sai com saldo zero, que é
        # o dele; insumo com lançamento não se apaga, então nenhum saldo fica sem insumo.
        balances = self._entries.list_balances(query.tenant_id, query.unit_id)
        return tuple(
            to_stock_item_result(ingredient, balances.get(ingredient.id, Decimal(0)))
            for ingredient in self._ingredients.list_all(query.tenant_id)
        )
