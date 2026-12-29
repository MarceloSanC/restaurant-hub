"""Adapter **provisório** de `Menu`: devolve o nome e o preço que vieram no pedido.

Vale até a Stage 11.4, que o troca por um adapter sobre a fachada de `catalog` (ADR 11.1.0001 §5).
Até lá, quem lança o pedido é quem diz o preço.
"""

from restaurant_hub.features.ordering.application.ports.out.menu import (
    MenuEntry,
    MenuSelection,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId


class InformedMenu:
    """O cardápio de quem ainda não tem cardápio."""

    def entries_for(
        self, tenant_id: TenantId, unit_id: UnitId, selections: tuple[MenuSelection, ...]
    ) -> tuple[MenuEntry, ...]:
        """O que cada seleção informou (L-MN1)."""
        return tuple(MenuEntry(s.informed_name, s.informed_price) for s in selections)
