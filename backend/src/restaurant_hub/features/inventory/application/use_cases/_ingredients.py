"""O insumo do pedido, ou a recusa — a mesma leitura dos use cases de lançamento."""

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
)


def existing_ingredient(
    ingredients: IngredientRepository, tenant_id: TenantId, ingredient_id: IngredientId
) -> Ingredient:
    """O insumo do restaurante.

    Raises:
        IngredientNotFoundError: não existe no restaurante.
    """
    ingredient = ingredients.find_by_id(tenant_id, ingredient_id)
    if ingredient is None:
        raise IngredientNotFoundError(ingredient_id)
    return ingredient
