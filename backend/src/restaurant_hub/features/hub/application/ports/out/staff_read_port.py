"""Port de saída: a equipe ativa da unidade (ADR 8.1.0001).

- **L-HT1 — endereço.** Só registros do par (restaurante, unidade).
- **L-HT2 — ativos.** Desligado não vem: ele não aparece no hub (ADR 4.1.0006).

Não autoriza, e nenhuma ordem é garantida.
"""

from typing import Protocol

from restaurant_hub.features.hub.domain.value_objects.facts import TeamMember
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId, UnitId


class StaffReadPort(Protocol):
    """A leitura de staff de que o hub depende."""

    def list_team(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TeamMember, ...]:
        """Os registros ativos da unidade (L-HT1, L-HT2)."""
        ...
