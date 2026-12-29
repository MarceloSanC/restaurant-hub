"""Fake in-memory de `IngredientRepository`; obedece L-IN1 a L-IN5 (suíte de contrato).

`ledger` é o livro que o fake de `StockEntryRepository` partilha: é por ele que `delete` sabe
se o insumo tem lançamento, como a FK faz no Postgres. `recipes`, do mesmo jeito, é partilhado
com o fake de `RecipeRepository`.
"""

from restaurant_hub.features.inventory.application.errors import (
    DuplicateIngredientNameError,
    IngredientInRecipeError,
    IngredientInUseError,
    IngredientNotFoundError,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


class InMemoryIngredientRepository:
    """Cadastro de insumos em memória."""

    def __init__(self) -> None:
        self._ingredients: dict[IngredientId, Ingredient] = {}
        self.ledger: dict[StockAddress, list[StockEntry]] = {}
        self.recipes: dict[tuple[TenantId, ProductId], Recipe] = {}

    def add(self, ingredient: Ingredient) -> None:
        self._refuse_taken_name(ingredient)
        self._ingredients[ingredient.id] = ingredient

    def find_by_id(self, tenant_id: TenantId, ingredient_id: IngredientId) -> Ingredient | None:
        found = self._ingredients.get(ingredient_id)
        return found if found is not None and found.tenant_id == tenant_id else None

    def list_all(self, tenant_id: TenantId) -> tuple[Ingredient, ...]:
        mine = [i for i in self._ingredients.values() if i.tenant_id == tenant_id]
        return tuple(sorted(mine, key=lambda i: (i.name, i.id)))

    def rename(self, ingredient: Ingredient) -> None:
        stored = self.find_by_id(ingredient.tenant_id, ingredient.id)
        if stored is None:
            raise IngredientNotFoundError(ingredient.id)
        self._refuse_taken_name(ingredient)
        self._ingredients[ingredient.id] = stored.rename(ingredient.name)

    def delete(self, tenant_id: TenantId, ingredient_id: IngredientId) -> None:
        if self.find_by_id(tenant_id, ingredient_id) is None:
            raise IngredientNotFoundError(ingredient_id)
        used_by = frozenset(
            recipe.product_id
            for recipe in self.recipes.values()
            if any(item.ingredient_id == ingredient_id for item in recipe.items)
        )
        if used_by:
            raise IngredientInRecipeError(ingredient_id, used_by)
        if any(a.ingredient_id == ingredient_id and book for a, book in self.ledger.items()):
            raise IngredientInUseError(ingredient_id)
        del self._ingredients[ingredient_id]

    def _refuse_taken_name(self, ingredient: Ingredient) -> None:
        for other in self.list_all(ingredient.tenant_id):
            if other.name == ingredient.name and other.id != ingredient.id:
                raise DuplicateIngredientNameError(ingredient.name)


_conforms: IngredientRepository = InMemoryIngredientRepository()
