"""Vendido x ficha técnica → consumo por insumo. Função pura, para a baixa do dia (Stage 9.6)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.domain.entities.recipe import Recipe
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
)


@dataclass(frozen=True)
class Consumption:
    """O que a venda consumiu, e o que ela não deixa saber.

    Attributes:
        by_ingredient: o total de cada insumo, na unidade de medida dele.
        without_recipe: os produtos vendidos sem ficha, ou com a ficha vazia. Ficam pendentes
            em vez de derrubar o dia (ADR 0.0.0034, item 2).
    """

    by_ingredient: Mapping[IngredientId, Decimal]
    without_recipe: frozenset[ProductId]


def consumption_of(sold: Mapping[ProductId, Decimal], recipes: Iterable[Recipe]) -> Consumption:
    """Soma, por insumo, `vendido * quantidade da ficha` de todos os produtos.

    **O total não é arredondado.** Venda fracionada (prato por quilo) pode dar mais casas do que
    a unidade de medida aceita; quem lança no estoque ajusta o total, uma vez só. Arredondar aqui
    somaria um erro por produto.

    Args:
        sold: porções vendidas por produto. Zero não consome nem fica pendente.
        recipes: as fichas do restaurante; as de produto não vendido são ignoradas.

    Raises:
        InvalidQuantityError: quantidade vendida negativa ou que não é número.
    """
    items = {recipe.product_id: recipe.items for recipe in recipes}
    totals: dict[IngredientId, Decimal] = {}
    without_recipe: set[ProductId] = set()
    for product_id, portions in sold.items():
        # `is_finite` antes de comparar: `NaN < 0` levantaria `InvalidOperation`.
        if not portions.is_finite() or portions < 0:
            raise InvalidQuantityError(f"venda do produto {product_id!r}: {portions}")
        if portions == 0:
            continue
        recipe_items = items.get(product_id, ())
        if not recipe_items:
            without_recipe.add(product_id)
        for item in recipe_items:
            consumed = portions * item.quantity.amount
            totals[item.ingredient_id] = totals.get(item.ingredient_id, Decimal(0)) + consumed
    return Consumption(by_ingredient=totals, without_recipe=frozenset(without_recipe))
