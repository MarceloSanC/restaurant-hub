"""Pontuação de justiça — quem está mais "devendo" um turno ruim (ADR 5.1.0001 §4).

Turno ruim: dia operacional de sábado ou domingo (1 ponto) e faixa que entra na madrugada
(1 ponto); os dois somam. A pontuação de um registro é a **taxa** de pontos por semana
trabalhada na janela, contando a semana em curso: quem volta de férias ou acabou de entrar
não paga de uma vez os fins de semana em que não estava. `Fraction`, nunca `float`, para o
desempate ser exato.
"""

from collections import Counter
from datetime import date, timedelta
from fractions import Fraction

from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.day_part import (
    DayPart,
    DayPartMap,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import Weekday
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange

HISTORY_WEEKS = 8
_WEEKEND = frozenset({Weekday.SATURDAY, Weekday.SUNDAY})
_WEEKEND_POINTS = 1
_OVERNIGHT_POINTS = 1


def is_weekend(operational_day: date) -> bool:
    """Se o dia operacional é sábado ou domingo."""
    return Weekday.from_date(operational_day) in _WEEKEND


def burden_points(operational_day: date, time_range: TimeRange, periods: DayPartMap) -> int:
    """Quantos pontos de turno ruim a faixa vale; 0 = turno comum."""
    points = 0
    if is_weekend(operational_day):
        points += _WEEKEND_POINTS
    if DayPart.OVERNIGHT in periods.minutes_by_part(time_range):
        points += _OVERNIGHT_POINTS
    return points


class BurdenLedger:
    """Os pontos de cada registro na janela do histórico mais a semana em curso."""

    def __init__(
        self, target: Schedule, history: tuple[Schedule, ...], periods: DayPartMap
    ) -> None:
        self._points: Counter[EmployeeId] = Counter()
        self._weeks: Counter[EmployeeId] = Counter()
        window_start = target.period.first_day - timedelta(weeks=HISTORY_WEEKS)
        for past in history:
            if past.period.first_day >= window_start:
                self._weeks.update(self._charge(past, periods))
        self._charge(target, periods)

    def _charge(self, schedule: Schedule, periods: DayPartMap) -> set[EmployeeId]:
        """Soma os pontos da escala e devolve quem trabalhou nela."""
        worked: set[EmployeeId] = set()
        for band in schedule.bands:
            points = burden_points(schedule.operational_day_of(band), band.time_range, periods)
            for demand in band.demands:
                for assignment in demand.assignments:
                    worked.add(assignment.employee_id)
                    self._points[assignment.employee_id] += points
        return worked

    def add(self, employee_id: EmployeeId, points: int) -> None:
        """Conta um turno que a proposta acabou de dar ao registro."""
        self._points[employee_id] += points

    def rate(self, employee_id: EmployeeId) -> Fraction:
        """Pontos por semana trabalhada, com a semana em curso no divisor."""
        return Fraction(self._points[employee_id], self._weeks[employee_id] + 1)
