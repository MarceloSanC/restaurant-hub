"""Port de saída: o previsto da escala vigente (ADR 7.4.0002).

- **L-SR1 — endereço.** Só turnos do par (restaurante, unidade).
- **L-SR2 — recorte.** Todos os turnos cujo dia operacional está no intervalo, e só eles.
- **L-SR3 — corte.** Cada dia do intervalo com escala traz o corte fotografado nela; os demais
  usam o corte atual do restaurante.

Não autoriza: o use case já autorizou com a permissão de ponto.
"""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift


@dataclass(frozen=True)
class PlannedPeriod:
    """O previsto de um intervalo de dias: os turnos e o corte de cada dia."""

    shifts: tuple[PlannedShift, ...]
    cutoffs: DayCutoffs


class ScheduleReadPort(Protocol):
    """A leitura de escala de que timeclock depende."""

    def list_planned(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> PlannedPeriod:
        """O previsto de `first_day` a `last_day`, inclusive (L-SR1 a L-SR3)."""
        ...
