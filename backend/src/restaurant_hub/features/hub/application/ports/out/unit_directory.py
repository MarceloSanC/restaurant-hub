"""Port de saída: as unidades que o ator enxerga (ADR 8.2.0001).

- **L-HU1 — são as do ator**: todas as do restaurante para o dono, as dos vínculos para os demais.
- **L-HU2 — ordem**: por nome e id.

**Enxergar não é poder ler o painel**: o use case autoriza cada uma no `AccessGuard`.
"""

from typing import Protocol

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef


class UnitDirectory(Protocol):
    """A lista de unidades de que o hub depende."""

    def visible_units(self, actor: Actor) -> tuple[UnitRef, ...]:
        """As unidades de `actor` (L-HU1, L-HU2).

        Raises:
            Exception: a recusa de identity, sem tradução.
        """
        ...
