"""Onde um saldo mora: um insumo, numa unidade de um restaurante."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class StockAddress:
    """O livro de lançamentos é um por endereço, e a numeração recomeça em cada um."""

    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId

    def __post_init__(self) -> None:
        for value, entity in (
            (self.tenant_id, "restaurante do estoque"),
            (self.unit_id, "unidade do estoque"),
            (self.ingredient_id, "insumo do estoque"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)
