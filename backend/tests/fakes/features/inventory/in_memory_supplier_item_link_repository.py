"""Fake in-memory de `SupplierItemLinkRepository`; obedece L-SL1 a L-SL3 (suíte de contrato)."""

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)


class InMemorySupplierItemLinkRepository:
    """As ligações em memória, sobre o cadastro que diz quais insumos existem."""

    def __init__(self, ingredients: InMemoryIngredientRepository) -> None:
        self._ingredients = ingredients
        self._links: dict[tuple[TenantId, UnitId, SupplierItem], SupplierItemLink] = {}

    def save(self, link: SupplierItemLink) -> None:
        if not self._ingredient_exists(link):
            raise IngredientNotFoundError(link.ingredient_id)
        self._links[(link.tenant_id, link.unit_id, link.supplier_item)] = link

    def list_by_supplier(
        self, tenant_id: TenantId, unit_id: UnitId, supplier_tax_id: str
    ) -> tuple[SupplierItemLink, ...]:
        # Insumo apagado leva a ligação junto (L-SL3), como a FK `CASCADE` faz no Postgres.
        return tuple(
            link
            for (tenant, unit, item), link in self._links.items()
            if (tenant, unit, item.supplier_tax_id) == (tenant_id, unit_id, supplier_tax_id)
            and self._ingredient_exists(link)
        )

    def _ingredient_exists(self, link: SupplierItemLink) -> bool:
        return self._ingredients.find_by_id(link.tenant_id, link.ingredient_id) is not None


_conforms: SupplierItemLinkRepository = InMemorySupplierItemLinkRepository(
    InMemoryIngredientRepository()
)
