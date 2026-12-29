"""Port de saída: quais relógios cada unidade tem (ADR 7.4.0001).

Diz só o que se pode mostrar. A credencial e o endereço da fonte ficam no adapter: nenhum use
case os recebe.

**As leis**:

- **L-CS1 — endereço.** Devolve só as fontes do par (restaurante, unidade).
- **L-CS2 — uma fonte, uma unidade.** O mesmo `source_id` não aparece em duas unidades do
  restaurante.

A ordem é a da configuração.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ConfiguredClockSource:
    """Uma fonte da unidade: o identificador estável e o nome que a tela mostra."""

    source_id: ClockSourceId
    name: str


class ClockSourceCatalog(Protocol):
    """As fontes configuradas."""

    def list_unit_sources(
        self, tenant_id: TenantId, unit_id: UnitId
    ) -> tuple[ConfiguredClockSource, ...]:
        """As fontes da unidade; vazio quando ela não tem relógio (L-CS1)."""
        ...
