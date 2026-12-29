"""Fake in-memory de `ReorderPointRepository`; obedece L-RP1 a L-RP4 (suíte de contrato)."""

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.reorder_point_repository import (
    ReorderPointRepository,
)
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)


class InMemoryReorderPointRepository:
    """Os pontos em memória, sobre o cadastro que diz quais insumos existem."""

    def __init__(self, ingredients: InMemoryIngredientRepository) -> None:
        self._ingredients = ingredients
        self._points: dict[StockAddress, ReorderPoint] = {}

    def save(self, point: ReorderPoint) -> None:
        if not self._ingredient_exists(point.address):
            raise IngredientNotFoundError(point.address.ingredient_id)
        self._points[point.address] = point

    def delete(self, address: StockAddress) -> None:
        self._points.pop(address, None)

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[ReorderPoint, ...]:
        # Insumo apagado leva o ponto junto (L-RP3), como a FK `CASCADE` faz no Postgres.
        return tuple(
            point
            for address, point in self._points.items()
            if (address.tenant_id, address.unit_id) == (tenant_id, unit_id)
            and self._ingredient_exists(address)
        )

    def _ingredient_exists(self, address: StockAddress) -> bool:
        return self._ingredients.find_by_id(address.tenant_id, address.ingredient_id) is not None


_conforms: ReorderPointRepository = InMemoryReorderPointRepository(InMemoryIngredientRepository())
