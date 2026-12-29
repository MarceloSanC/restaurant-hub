"""Adapter de saída: o `UnitDirectory` do hub sobre a fachada das unidades visíveis de identity.

Mora ao lado do guard porque a aresta hub → identity é uma só no `.importlinter` (ADR 8.1.0001).
"""

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef
from restaurant_hub.features.hub.domain.value_objects.identifiers import UnitId
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityVisibleUnitsFacade,
)


class LocalUnitDirectory:
    """As unidades do ator, no mesmo processo."""

    def __init__(self, facade: IdentityVisibleUnitsFacade) -> None:
        self._facade = facade

    def visible_units(self, actor: Actor) -> tuple[UnitRef, ...]:
        """L-HU1, L-HU2 — a ordem é a de identity.

        Raises:
            TypeError: `actor` não veio do guard do hub — defeito de wiring, não um 403.
        """
        if not isinstance(actor, AccessPrincipal):
            msg = f"ator não autenticado por identity: {type(actor).__name__}"
            raise TypeError(msg)
        return tuple(
            UnitRef(unit_id=UnitId(unit.unit_id), name=unit.name, timezone=unit.timezone)
            for unit in self._facade.visible_units(actor)
        )
