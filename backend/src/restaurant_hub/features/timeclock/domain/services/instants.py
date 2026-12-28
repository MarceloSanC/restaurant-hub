"""Conversão entre o relógio da unidade e o instante, e as contas de minuto.

A conciliação inteira corre em **instantes** (UTC): na mudança de horário de verão o relógio
da unidade repete ou pula uma hora, e nele as marcações sairiam de ordem e a noite teria uma
hora a mais ou a menos. O relógio só volta na saída.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo

from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift

ONE_MINUTE = timedelta(minutes=1)


def to_instant(wall_clock: datetime, zone: tzinfo) -> datetime:
    """O instante de um horário da unidade.

    Horário repetido vale na primeira passagem; horário pulado anda para a frente o tamanho do
    pulo (PEP 495, `fold=0`): o fim às 00:00 que não existiu é a 01:00 daquele dia.
    """
    return wall_clock.replace(tzinfo=zone, fold=0).astimezone(UTC)


def to_wall_clock(instant: datetime, zone: tzinfo) -> datetime:
    """O horário da unidade num instante, ingênuo."""
    return instant.astimezone(zone).replace(tzinfo=None, fold=0)


def minutes_between(start: datetime, end: datetime) -> int:
    """Minutos inteiros de `start` a `end`."""
    return (end - start) // ONE_MINUTE


def midpoint(start: datetime, end: datetime) -> datetime:
    """O meio, no minuto de cima.

    Quem marca exatamente no meio é do lado de lá. Para baixo, um vão de um minuto cairia sobre
    o próprio `start` e levaria a saída junto.
    """
    return start + ((minutes_between(start, end) + 1) // 2) * ONE_MINUTE


@dataclass(frozen=True)
class ShiftSpan:
    """Um turno previsto com início e fim já em instantes."""

    shift: PlannedShift
    start: datetime
    end: datetime

    @classmethod
    def of(cls, shift: PlannedShift, zone: tzinfo) -> "ShiftSpan":
        """Converte o turno. O fim nunca passa para antes do início, nem na hora pulada."""
        start = to_instant(shift.start, zone)
        return cls(shift=shift, start=start, end=max(start, to_instant(shift.end, zone)))
