"""Fake de `Menu` com preços próprios, que ignora o que foi informado.

É como a Stage 11.4 o verá: o nome e o preço vêm do cardápio. Serve para provar que o pedido
copia o que o port devolve, e não o que veio no command.
"""

from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuEntry,
    MenuSelection,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId


class InMemoryMenu:
    """O cardápio em memória, por produto."""

    def __init__(self) -> None:
        self.entries: dict[str, MenuEntry] = {}

    def entries_for(
        self, tenant_id: TenantId, unit_id: UnitId, selections: tuple[MenuSelection, ...]
    ) -> tuple[MenuEntry, ...]:
        return tuple(
            self.entries.get(s.product_id, MenuEntry(s.informed_name, s.informed_price))
            for s in selections
        )


_conforms: Menu = InMemoryMenu()
