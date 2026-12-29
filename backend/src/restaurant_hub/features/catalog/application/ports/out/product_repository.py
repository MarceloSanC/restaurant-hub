"""Port de saída: persistência de `Product`.

**As leis** (provadas pelo contrato contra o fake e contra o Postgres):

- **L-PR1 — `add` insere, nunca sobrescreve.** Id já usado, em qualquer restaurante, é
  `ProductAlreadyExistsError`.
- **L-PR2 — tudo é do tenant.** Toda leitura e escrita filtra pelo tenant; o produto de outro
  restaurante é indistinguível do inexistente.
- **L-PR3 — código do PDV único no restaurante**, ativo ou não, por igualdade exata. Vários
  produtos podem não ter código, e restaurantes diferentes podem repetir o mesmo.
- **L-PR4 — `update` é condicional à versão anterior.** Grava só se a versão gravada for
  `product.version - 1`; senão `ProductVersionConflictError`, com a versão atual, e nada muda.
- **L-PR5 — ordem total.** As listas saem por nome e, no empate, por id, na ordem dos pontos
  de código (ADR 3.3.0003).
- **L-PR6 — `import_products` grava o que couber, numa transação só, e diz o que gravou.** Fica de
  fora, sem erro: o produto novo cujo código (ou id) já tem dono; o ligado que não é do tenant,
  cuja versão gravada não é a anterior, ou cujo código já tem dono. Do ligado só mudam o código e a
  versão.
"""

from collections.abc import Sequence
from typing import Protocol

from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode


class ProductRepository(Protocol):
    """Os produtos do restaurante."""

    def add(self, product: Product) -> None:
        """Insere o produto.

        Raises:
            ProductAlreadyExistsError: id já usado (L-PR1).
            PosCodeAlreadyUsedError: código do PDV de outro produto do tenant (L-PR3).
        """
        ...

    def update(self, product: Product) -> None:
        """Grava o produto sobre a versão imediatamente anterior à dele (L-PR4).

        Raises:
            ProductNotFoundError: id inexistente no tenant (L-PR2).
            ProductVersionConflictError: a versão gravada não é a anterior (L-PR4).
            PosCodeAlreadyUsedError: código do PDV de outro produto do tenant (L-PR3).
        """
        ...

    def import_products(
        self, tenant_id: TenantId, new: Sequence[Product], linked: Sequence[Product]
    ) -> frozenset[ProductId]:
        """Insere os `new` e grava o código dos `linked`; devolve os ids gravados (L-PR6).

        Os códigos e os ids não se repetem no pedido.
        """
        ...

    def find_by_id(self, tenant_id: TenantId, product_id: ProductId) -> Product | None:
        """O produto do tenant, ou `None` (L-PR2)."""
        ...

    def list_by_tenant(
        self, tenant_id: TenantId, *, include_inactive: bool, limit: int | None, offset: int
    ) -> tuple[Product, ...]:
        """Até `limit` produtos do tenant depois dos `offset` primeiros (L-PR5); `None`, todos."""
        ...

    def list_by_ids(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Product, ...]:
        """Os produtos pedidos que são do tenant, ativos ou não; os demais são omitidos."""
        ...

    def list_by_pos_codes(
        self, tenant_id: TenantId, pos_codes: frozenset[PosCode]
    ) -> tuple[Product, ...]:
        """Os produtos do tenant com um dos códigos, ativos ou não."""
        ...
