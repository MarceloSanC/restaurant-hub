"""Value objects do período nomeado do dia — `DayPart` e `DayPartMap`.

Staff guarda só os **nomes** (manhã, tarde, noite, madrugada) da preferência de turno; o
mapa nome → horas é de scheduling (ADR 3.1.0004; doc §3.2). O tipo é **deste** BC, com nome
próprio: a preferência atravessa a fronteira como valor (`"night"`), nunca como o enum de
staff. Os quatro valores são os mesmos — a paridade é travada por teste.

O mapa é configuração sem fonte legal: os horários vivem só em `DayPartMap.default()`
(ADR 5.1.0001 §5) e o auto-preenchimento é o único consumidor.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum
from itertools import pairwise

from restaurant_hub.features.scheduling.domain.exceptions.errors import (
    InvalidEvaluationInputError,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange

_ONE_DAY = timedelta(days=1)
_ONE_MINUTE = timedelta(minutes=1)


class DayPart(StrEnum):
    """Os quatro períodos nomeados do dia; `OVERNIGHT` é a madrugada."""

    MORNING = "morning"
    AFTERNOON = "afternoon"
    NIGHT = "night"
    OVERNIGHT = "overnight"


@dataclass(frozen=True)
class DayPartMap:
    """O início de cada período; cada um vai até o início do seguinte, e a noite até a madrugada.

    Attributes:
        overnight_start: início da madrugada, o primeiro período do dia civil.
        morning_start: início da manhã.
        afternoon_start: início da tarde.
        night_start: início da noite — vai até a madrugada do dia seguinte.
    """

    overnight_start: time
    morning_start: time
    afternoon_start: time
    night_start: time

    def __post_init__(self) -> None:
        starts = [start for _, start in self._starts()]
        for start in starts:
            if start.tzinfo is not None or start.second != 0 or start.microsecond != 0:
                raise InvalidEvaluationInputError(
                    "início de período do dia deve ser ingênuo e de minuto inteiro"
                )
        if any(earlier >= later for earlier, later in pairwise(starts)):
            raise InvalidEvaluationInputError(
                "os períodos do dia devem começar na ordem madrugada, manhã, tarde, noite"
            )

    @classmethod
    def default(cls) -> "DayPartMap":
        """Madrugada 00h, manhã 06h, tarde 12h, noite 18h — o único sítio desses valores."""
        return cls(
            overnight_start=time(0),
            morning_start=time(6),
            afternoon_start=time(12),
            night_start=time(18),
        )

    def minutes_by_part(self, time_range: TimeRange) -> dict[DayPart, int]:
        """Minutos de relógio da faixa em cada período que ela toca, na ordem em que os toca."""
        minutes: dict[DayPart, int] = {}
        for period, start, end in self._windows(time_range):
            shared = min(end, time_range.end) - max(start, time_range.start)
            if shared > timedelta(0):
                minutes[period] = minutes.get(period, 0) + shared // _ONE_MINUTE
        return minutes

    def dominant_part(self, time_range: TimeRange) -> DayPart:
        """O período com mais minutos da faixa; no empate, o que a faixa toca primeiro."""
        minutes = self.minutes_by_part(time_range)
        return max(minutes, key=lambda period: minutes[period])

    def _starts(self) -> tuple[tuple[DayPart, time], ...]:
        return (
            (DayPart.OVERNIGHT, self.overnight_start),
            (DayPart.MORNING, self.morning_start),
            (DayPart.AFTERNOON, self.afternoon_start),
            (DayPart.NIGHT, self.night_start),
        )

    def _windows(self, time_range: TimeRange) -> list[tuple[DayPart, datetime, datetime]]:
        """As janelas de período da véspera do início da faixa ao dia seguinte do fim."""
        day = time_range.start.date() - _ONE_DAY
        boundaries: list[tuple[DayPart, datetime]] = []
        while day <= time_range.end.date() + _ONE_DAY:
            boundaries.extend((p, datetime.combine(day, start)) for p, start in self._starts())
            day += _ONE_DAY
        return [(period, start, end) for (period, start), (_, end) in pairwise(boundaries)]
