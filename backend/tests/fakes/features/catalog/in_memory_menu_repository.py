"""Fake in-memory do `MenuRepository`, sob as mesmas leis L-MN* do adapter Postgres."""

from restaurant_hub.features.catalog.application.errors import (
    MenuItemVersionConflictError,
    ProductNotFoundError,
)
from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.domain.entities.menu_item import UNWRITTEN_VERSION, MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.services.menu import MenuLine
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository


class InMemoryMenuRepository:
    """Itens e esgotados em memória, sobre os produtos do outro fake; `calls` registra."""

    def __init__(self, products: InMemoryProductRepository) -> None:
        self._products = products
        self._items: dict[tuple[TenantId, ProductId], MenuItem] = {}
        self._sold_out: set[tuple[TenantId, UnitId, ProductId]] = set()
        self.calls: list[str] = []

    def find_item(self, tenant_id: TenantId, product_id: ProductId) -> MenuItem | None:
        self.calls.append("find_item")
        return self._items.get((tenant_id, product_id))

    def list_items(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[MenuItem, ...]:
        self.calls.append("list_items")
        return tuple(
            item
            for (tenant, product_id), item in self._items.items()
            if tenant == tenant_id and product_id in product_ids
        )

    def list_lines(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuLine, ...]:
        self.calls.append("list_lines")
        return tuple(
            MenuLine(product, item, (tenant_id, unit_id, product.id) in self._sold_out)
            for product in self._products._of(tenant_id)
            if (item := self._items.get((tenant_id, product.id))) is not None
        )

    def save(self, item: MenuItem) -> None:
        self.calls.append("save")
        address = (item.tenant_id, item.product_id)
        stored = self._items.get(address)
        current = stored.version if stored is not None else UNWRITTEN_VERSION
        expected = item.version - 1
        if expected == UNWRITTEN_VERSION:
            self._product(*address)
        if current != expected:
            raise MenuItemVersionConflictError(expected, current)
        self._items[address] = item

    def set_sold_out(
        self, tenant_id: TenantId, unit_id: UnitId, product_id: ProductId, *, sold_out: bool
    ) -> None:
        self.calls.append("set_sold_out")
        mark = (tenant_id, unit_id, product_id)
        if not sold_out:
            self._sold_out.discard(mark)
            return
        self._product(tenant_id, product_id)
        self._sold_out.add(mark)

    def _product(self, tenant_id: TenantId, product_id: ProductId) -> Product:
        """L-MN1 — o que a FK composta faz no banco."""
        for product in self._products._of(tenant_id):
            if product.id == product_id:
                return product
        raise ProductNotFoundError(product_id)


_conforms: MenuRepository = InMemoryMenuRepository(InMemoryProductRepository())
