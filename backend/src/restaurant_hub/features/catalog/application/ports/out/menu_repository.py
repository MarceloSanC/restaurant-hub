"""Port de saída: os dados de cardápio dos produtos e o esgotado por unidade (ADR 11.3.0001).

**As leis** (provadas pelo contrato contra o fake e contra o Postgres):

- **L-MN1 — tudo é do tenant.** Toda leitura e escrita filtra pelo tenant. Gravar sobre produto
  que não é dele é `ProductNotFoundError`, como o inexistente.
- **L-MN2 — `save` é condicional à versão anterior.** Grava só se a versão gravada for
  `item.version - 1`, em que "nunca gravado" conta como 0; senão
  `MenuItemVersionConflictError`, com a versão atual, e nada muda.
- **L-MN3 — o preço volta exato**, com as duas casas.
- **L-MN4 — o esgotado é de um par (unidade, produto).** Marcar numa unidade não muda outra;
  marcar o já marcado e desmarcar o não marcado não mudam nada nem falham.
- **L-MN5 — `list_lines` traz cada produto que tem item gravado, uma vez**, ativo ou não, com ou
  sem preço. Não filtra nem promete ordem: isso é de `build_menu`.
"""

from typing import Protocol

from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.services.menu import MenuLine
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)


class MenuRepository(Protocol):
    """O cardápio do restaurante."""

    def find_item(self, tenant_id: TenantId, product_id: ProductId) -> MenuItem | None:
        """O item gravado do produto, ou `None` (L-MN1)."""
        ...

    def list_items(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[MenuItem, ...]:
        """Os itens gravados dos produtos pedidos; os demais são omitidos."""
        ...

    def list_lines(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[MenuLine, ...]:
        """Os produtos com item gravado e o esgotado deles na unidade, numa leitura (L-MN5)."""
        ...

    def save(self, item: MenuItem) -> None:
        """Grava o item sobre a versão imediatamente anterior à dele (L-MN2).

        Raises:
            ProductNotFoundError: na primeira gravação, produto inexistente no tenant (L-MN1).
            MenuItemVersionConflictError: a versão gravada não é a anterior (L-MN2).
        """
        ...

    def set_sold_out(
        self, tenant_id: TenantId, unit_id: UnitId, product_id: ProductId, *, sold_out: bool
    ) -> None:
        """Marca ou desmarca o produto como esgotado na unidade (L-MN4).

        Raises:
            ProductNotFoundError: ao marcar produto inexistente no tenant (L-MN1).
        """
        ...
