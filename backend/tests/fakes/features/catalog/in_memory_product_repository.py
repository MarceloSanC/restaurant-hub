"""Fake in-memory do `ProductRepository`, sob as mesmas leis L-PR* do adapter Postgres."""

from collections.abc import Sequence

from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode


class InMemoryProductRepository:
    """Produtos num dicionário por id; `calls` registra cada operação."""

    def __init__(self) -> None:
        self._products: dict[ProductId, Product] = {}
        self.calls: list[str] = []

    def add(self, product: Product) -> None:
        self.calls.append("add")
        if product.id in self._products:
            raise ProductAlreadyExistsError(product.id)
        self._check_pos_code(product)
        self._products[product.id] = product

    def update(self, product: Product) -> None:
        self.calls.append("update")
        stored = self._products.get(product.id)
        if stored is None or stored.tenant_id != product.tenant_id:
            raise ProductNotFoundError(product.id)
        if stored.version != product.version - 1:
            raise ProductVersionConflictError(product.version - 1, stored.version)
        self._check_pos_code(product)
        self._products[product.id] = product

    def import_products(
        self, tenant_id: TenantId, new: Sequence[Product], linked: Sequence[Product]
    ) -> frozenset[ProductId]:
        self.calls.append("import_products")
        written: set[ProductId] = set()
        for product in linked:
            stored = self._products.get(product.id)
            if stored is None or stored.tenant_id != tenant_id or self._code_is_taken(product):
                continue
            if stored.version == product.version - 1:
                self._products[product.id] = stored.edit(
                    name=stored.name,
                    group=stored.group,
                    pos_code=product.pos_code,
                    active=stored.active,
                )
                written.add(product.id)
        for product in new:
            if product.id not in self._products and not self._code_is_taken(product):
                self._products[product.id] = product
                written.add(product.id)
        return frozenset(written)

    def find_by_id(self, tenant_id: TenantId, product_id: ProductId) -> Product | None:
        self.calls.append("find_by_id")
        stored = self._products.get(product_id)
        return stored if stored is not None and stored.tenant_id == tenant_id else None

    def list_by_tenant(
        self, tenant_id: TenantId, *, include_inactive: bool, limit: int | None, offset: int
    ) -> tuple[Product, ...]:
        self.calls.append("list_by_tenant")
        found = [p for p in self._of(tenant_id) if include_inactive or p.active]
        return tuple(found[offset : None if limit is None else offset + limit])

    def list_by_ids(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Product, ...]:
        self.calls.append("list_by_ids")
        return tuple(p for p in self._of(tenant_id) if p.id in product_ids)

    def list_by_pos_codes(
        self, tenant_id: TenantId, pos_codes: frozenset[PosCode]
    ) -> tuple[Product, ...]:
        self.calls.append("list_by_pos_codes")
        return tuple(p for p in self._of(tenant_id) if p.pos_code in pos_codes)

    def _of(self, tenant_id: TenantId) -> list[Product]:
        """Os produtos do tenant na ordem total (L-PR5)."""
        found = [p for p in self._products.values() if p.tenant_id == tenant_id]
        return sorted(found, key=lambda p: (p.name, p.id))

    def _check_pos_code(self, product: Product) -> None:
        """L-PR3 — o que o índice único faz no banco."""
        if product.pos_code is not None and self._code_is_taken(product):
            raise PosCodeAlreadyUsedError(product.pos_code.value)

    def _code_is_taken(self, product: Product) -> bool:
        return product.pos_code is not None and any(
            other.id != product.id and other.pos_code == product.pos_code
            for other in self._of(product.tenant_id)
        )


_conforms: ProductRepository = InMemoryProductRepository()
