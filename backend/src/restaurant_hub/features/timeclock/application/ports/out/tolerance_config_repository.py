"""Port de saída: as tolerâncias do restaurante (Stage 7.4).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-TC1** — `find_tolerances` é `None` até a primeira gravação: o default é do domínio, e
  não do banco.
- **L-TC2** — `save_tolerances` cria ou substitui; de duas gravações, vale a última.
- **L-TC3** — um restaurante não vê nem altera o outro.
"""

from typing import Protocol

from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


class ToleranceConfigRepository(Protocol):
    """Persistência das tolerâncias."""

    def find_tolerances(self, tenant_id: TenantId) -> ToleranceConfig | None:
        """As gravadas, ou `None` (L-TC1)."""
        ...

    def save_tolerances(self, tenant_id: TenantId, tolerances: ToleranceConfig) -> None:
        """Cria ou substitui (L-TC2)."""
        ...
