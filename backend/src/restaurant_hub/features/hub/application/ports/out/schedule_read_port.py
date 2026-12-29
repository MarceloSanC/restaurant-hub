"""Port de saída: as vagas da escala vigente (ADR 8.1.0001).

- **L-HS1 — endereço.** Só vagas do par (restaurante, unidade).
- **L-HS2 — recorte.** Só os dias do intervalo, nas vagas e em `scheduled_days`.
- **L-HS3 — sem escala.** Dia sem escala fica fora de `scheduled_days`; dia com escala e sem vaga
  fica dentro.

Não autoriza: o use case já autorizou.
"""

from datetime import date
from typing import Protocol

from restaurant_hub.features.hub.domain.value_objects.facts import UnitStaffing
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId, UnitId


class ScheduleReadPort(Protocol):
    """A leitura de escala de que o hub depende."""

    def read_staffing(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitStaffing:
        """As vagas de `first_day` a `last_day`, inclusive (L-HS1 a L-HS3)."""
        ...
