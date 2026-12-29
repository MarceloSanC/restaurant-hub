"""Use case: gravar a ficha técnica de um produto (Stage 9.5)."""

from restaurant_hub.features.inventory.application.dtos.commands import SaveRecipeCommand
from restaurant_hub.features.inventory.application.dtos.results import (
    RecipeResult,
    to_recipe_result,
)
from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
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
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe, RecipeItem
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity


class SaveRecipeUseCase:
    """Substitui a ficha inteira sobre a versão que o editor viu.

    Produto desativado também aceita ficha: a venda atrasada dele ainda dá baixa.
    """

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

    def execute(self, command: SaveRecipeCommand) -> RecipeResult:
        """Grava e devolve a ficha.

        Raises:
            ProductNotFoundError: o produto não existe no restaurante.
            IngredientNotFoundError: um dos insumos não existe no restaurante.
            InvalidQuantityError: quantidade zero, negativa ou com casas demais para a medida.
            DuplicateRecipeIngredientError: o mesmo insumo duas vezes.
            RecipeVersionConflictError: alguém gravou a ficha depois que o editor a leu.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020) — o restaurante inteiro.
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=command.tenant_id
        )
        ensure_product_exists(self._products, command.tenant_id, command.product_id)
        ingredients = self._ingredients.list_all(command.tenant_id)
        known: dict[IngredientId, Ingredient] = {i.id: i for i in ingredients}
        items: list[RecipeItem] = []
        for item in command.items:
            ingredient = known.get(item.ingredient_id)
            if ingredient is None:
                raise IngredientNotFoundError(item.ingredient_id)
            items.append(RecipeItem(ingredient.id, Quantity(item.quantity, ingredient.measure)))
        recipe = Recipe(
            tenant_id=command.tenant_id,
            product_id=command.product_id,
            items=tuple(items),
            version=command.expected_version + 1,
        )
        self._recipes.save(recipe)
        return to_recipe_result(command.product_id, recipe, ingredients)
