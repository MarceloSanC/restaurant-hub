"""Fake in-memory de `SupplierItemLinkRepository`; obedece L-SL1 a L-SL4 (suíte de contrato)."""

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
    SupplierItemDecision,
    SupplierItemLink,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)


class InMemorySupplierItemLinkRepository:
    """As ligações e as marcas em memória, sobre o cadastro que diz quais insumos existem."""

    def __init__(self, ingredients: InMemoryIngredientRepository) -> None:
        self._ingredients = ingredients
        self._links: dict[tuple[TenantId, UnitId, SupplierItem], SupplierItemDecision] = {}

    def save(self, link: SupplierItemLink) -> None:
        if not self._stands(link):
            raise IngredientNotFoundError(link.ingredient_id)
        self._links[(link.tenant_id, link.unit_id, link.supplier_item)] = link

    def save_mark(self, mark: NotStockItem, *, marked: bool) -> None:
        key = (mark.tenant_id, mark.unit_id, mark.supplier_item)
        if marked:
            self._links[key] = mark
        elif isinstance(self._links.get(key), NotStockItem):
            del self._links[key]

    def list_by_supplier(
        self, tenant_id: TenantId, unit_id: UnitId, supplier_tax_id: str
    ) -> tuple[SupplierItemDecision, ...]:
        # Insumo apagado leva a ligação junto (L-SL3), como a FK `CASCADE` faz no Postgres.
        return tuple(
            link
            for (tenant, unit, item), link in self._links.items()
            if (tenant, unit, item.supplier_tax_id) == (tenant_id, unit_id, supplier_tax_id)
            and self._stands(link)
        )

    def _stands(self, decision: SupplierItemDecision) -> bool:
        if isinstance(decision, NotStockItem):
            return True
        return self._ingredients.find_by_id(decision.tenant_id, decision.ingredient_id) is not None


_conforms: SupplierItemLinkRepository = InMemorySupplierItemLinkRepository(
    InMemoryIngredientRepository()
)
