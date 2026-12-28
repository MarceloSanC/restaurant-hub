"""Value object DayCutoffs — o horário de corte que abre cada dia operacional.

O corte é fotografado em cada escala (ADR 4.1.0009), então um período pode ter mais de um. Vem
por dia, e não por turno: a janela precisa do corte também no dia em que a pessoa não trabalha.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, time

from restaurant_hub.features.timeclock.domain.exceptions.errors import InvalidDayCutoffError


@dataclass(frozen=True)
class DayCutoffs:
    """Cortes por dia operacional.

    Attributes:
        current: o corte da configuração atual, para dia sem escala.
        by_day: o corte fotografado na escala que contém o dia.
    """

    current: time
    by_day: Mapping[date, time] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for cutoff in (self.current, *self.by_day.values()):
            if cutoff.tzinfo is not None or cutoff.second != 0 or cutoff.microsecond != 0:
                raise InvalidDayCutoffError

    def opening(self, day: date) -> time:
        """O horário em que `day` começa."""
        return self.by_day.get(day, self.current)
