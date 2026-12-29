"""Fake in-memory de `RecipeRepository`; obedece L-RC1 a L-RC6 (suíte de contrato).

Guarda as fichas no fake de insumos, que as consulta ao apagar, como a FK faz no Postgres.
"""

from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId, TenantId
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)


class InMemoryRecipeRepository:
    """Fichas técnicas em memória."""

    def __init__(self, ingredients: InMemoryIngredientRepository) -> None:
        self._ingredients = ingredients
        self._recipes = ingredients.recipes

    def save(self, recipe: Recipe) -> None:
        for item in recipe.items:
            if self._ingredients.find_by_id(recipe.tenant_id, item.ingredient_id) is None:
                raise IngredientNotFoundError(item.ingredient_id)
        stored = self.find_by_product(recipe.tenant_id, recipe.product_id)
        current = stored.version if stored is not None else 0
        if current != recipe.version - 1:
            raise RecipeVersionConflictError(recipe.version - 1, current)
        self._recipes[recipe.tenant_id, recipe.product_id] = recipe

    def find_by_product(self, tenant_id: TenantId, product_id: ProductId) -> Recipe | None:
        return self._recipes.get((tenant_id, product_id))

    def list_by_products(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Recipe, ...]:
        found = (self.find_by_product(tenant_id, product_id) for product_id in product_ids)
        return tuple(recipe for recipe in found if recipe is not None)

    def list_product_ids_with_items(self, tenant_id: TenantId) -> frozenset[ProductId]:
        return frozenset(
            recipe.product_id
            for recipe in self._recipes.values()
            if recipe.tenant_id == tenant_id and recipe.items
        )


_conforms: RecipeRepository = InMemoryRecipeRepository(InMemoryIngredientRepository())
