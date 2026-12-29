"""Agregado Recipe — a ficha técnica de um produto vendido.

Diz quanto de cada insumo sai do estoque quando se vende **uma** porção do produto. É do
restaurante, como o produto e o insumo, e vale para todas as unidades.

Ficha **sem itens** é legítima: é como se desfaz uma ficha. O produto volta a contar como sem
ficha, e a versão continua, para que quem editava a anterior não grave por cima sem ver.
"""

from dataclasses import dataclass

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    DuplicateRecipeIngredientError,
    InvalidIdentifierError,
    InvalidQuantityError,
    InvalidRecipeVersionError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity


@dataclass(frozen=True)
class RecipeItem:
    """Um insumo da ficha e a quantidade por porção, na unidade de medida dele."""

    ingredient_id: IngredientId
    quantity: Quantity

    def __post_init__(self) -> None:
        if not self.ingredient_id.strip():
            raise InvalidIdentifierError("insumo da ficha técnica")
        if self.quantity.amount == 0:
            raise InvalidQuantityError("na ficha técnica deve ser maior que zero")


@dataclass(frozen=True, eq=False)
class Recipe:
    """A ficha técnica de um produto. Igualdade por identidade: restaurante e produto.

    Attributes:
        tenant_id: o restaurante dono.
        product_id: o produto, de catalog.
        items: os insumos, sem repetição e sem ordem significativa.
        version: 1 na primeira gravação, mais um a cada substituição.
    """

    tenant_id: TenantId
    product_id: ProductId
    items: tuple[RecipeItem, ...]
    version: int

    def __post_init__(self) -> None:
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante da ficha técnica")
        if not self.product_id.strip():
            raise InvalidIdentifierError("produto da ficha técnica")
        if self.version < 1:
            raise InvalidRecipeVersionError(self.version)
        seen: set[IngredientId] = set()
        for item in self.items:
            if item.ingredient_id in seen:
                raise DuplicateRecipeIngredientError(item.ingredient_id)
            seen.add(item.ingredient_id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Recipe):
            return NotImplemented
        return (self.tenant_id, self.product_id) == (other.tenant_id, other.product_id)

    def __hash__(self) -> int:
        return hash((self.tenant_id, self.product_id))
