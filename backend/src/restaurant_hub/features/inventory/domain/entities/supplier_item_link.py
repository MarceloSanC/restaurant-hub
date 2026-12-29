"""O que a unidade decidiu sobre um item de fornecedor, lembrado na próxima nota dela.

Ou o item é um insumo (`SupplierItemLink`), ou não é estoque (`NotStockItem`): são dois tipos, e não
um com campos opcionais, para que o item ligado e marcado ao mesmo tempo não se escreva.
"""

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


@dataclass(frozen=True)
class NotStockItem:
    """A marca de que o item não é estoque (frete, limpeza, utensílio): ele nunca lança no livro.

    A identidade e o alcance são os da ligação, e uma substitui a outra (ADR 9.4.0003).
    """

    tenant_id: TenantId
    unit_id: UnitId
    supplier_item: SupplierItem

    def __post_init__(self) -> None:
        for value, entity in (
            (self.tenant_id, "restaurante da marca"),
            (self.unit_id, "unidade da marca"),
        ):
            if not value.strip():
                raise InvalidIdentifierError(entity)


type SupplierItemDecision = SupplierItemLink | NotStockItem
