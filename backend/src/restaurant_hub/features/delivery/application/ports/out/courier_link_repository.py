"""Port de saída: persistência de `CourierLink`.

**As leis** (pelo contrato, contra o fake e contra o Postgres):

- **L-CL1 — uma saída tem no máximo um link.** `save` põe o novo no lugar do anterior, que deixa de
  ser achado na hora.
- **L-CL2 — ler e apagar pela saída é da unidade**, como L-RU1; apagar o que não existe não falha.
- **L-CL3 — `find_by_fingerprint` é a única leitura sem restaurante**, e é ela que diz qual ele é.
"""

from typing import Protocol

from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


class CourierLinkRepository(Protocol):
    """Os links das saídas."""

    def save(self, link: CourierLink) -> None:
        """Grava o link da saída, no lugar do que houver (L-CL1)."""
        ...

    def delete(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> None:
        """Apaga o link da saída, se houver (L-CL2)."""
        ...

    def find_by_run(
        self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId
    ) -> CourierLink | None:
        """O link da saída, ou `None` (L-CL2)."""
        ...

    def find_by_fingerprint(self, fingerprint: str) -> CourierLink | None:
        """O link com esta impressão digital, de qualquer restaurante, ou `None` (L-CL3)."""
        ...
