"""Use case: ler a ficha técnica de um produto (Stage 9.5)."""

from restaurant_hub.features.inventory.application.dtos.queries import GetRecipeQuery
from restaurant_hub.features.inventory.application.dtos.results import (
    RecipeResult,
    to_recipe_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import (
    ProductReadPort,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)
from restaurant_hub.features.inventory.application.use_cases._products import ensure_product_exists


class GetRecipeUseCase:
    """A ficha com os insumos do cadastro; sem ficha, versão zero e nenhum item."""

    def __init__(
        self,
        recipes: RecipeRepository,
        ingredients: IngredientRepository,
        products: ProductReadPort,
        guard: AccessGuard,
    ) -> None:
        self._recipes = recipes
        self._ingredients = ingredients
        self._products = products
        self._guard = guard

    def execute(self, query: GetRecipeQuery) -> RecipeResult:
        """A ficha do produto.

        Raises:
            ProductNotFoundError: o produto não existe no restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020) — o restaurante inteiro.
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=query.tenant_id
        )
        ensure_product_exists(self._products, query.tenant_id, query.product_id)
        recipe = self._recipes.find_by_product(query.tenant_id, query.product_id)
        # O cadastro depois da ficha: insumo que está nela não se apaga.
        ingredients = self._ingredients.list_all(query.tenant_id)
        return to_recipe_result(query.product_id, recipe, ingredients)
