"""A ligação de um item de fornecedor a um insumo, lembrada na próxima nota da unidade."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.inventory.domain.value_objects.conversion_factor import (
    ConversionFactor,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem


@dataclass(frozen=True)
class SupplierItemLink:
    """Identidade: a unidade do restaurante e o item do fornecedor. Ligar de novo substitui.

    É da **unidade**, e não do restaurante: quem a muda só alcança o próprio estoque
    (ADR 9.4.0002).
    """

    tenant_id: TenantId
    unit_id: UnitId
    supplier_item: SupplierItem
    ingredient_id: IngredientId
    factor: ConversionFactor

    def __post_init__(self) -> None:
        for value, entity in (
            (self.tenant_id, "restaurante da ligação"),
            (self.unit_id, "unidade da ligação"),
            (self.ingredient_id, "insumo da ligação"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)
