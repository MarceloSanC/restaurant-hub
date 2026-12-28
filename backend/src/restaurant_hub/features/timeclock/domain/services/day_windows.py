"""Janela do dia — a que dia operacional pertence cada marcação (`attendance.md` §4.1).

A fronteira é o corte do restaurante, afastado quando há turno perto dele. Dias cujos turnos se
encostam não têm fronteira entre si e são lidos numa janela só.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from restaurant_hub.features.timeclock.domain.services.instants import (
    ShiftSpan,
    midpoint,
    to_instant,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs

_MARGIN = timedelta(hours=3)
_ONE_DAY = timedelta(days=1)

SpansByDay = Mapping[date, Sequence[ShiftSpan]]


@dataclass(frozen=True)
class DayWindow:
    """Intervalo `[start, end)` cujas marcações contam para os dias.

    Attributes:
        first_day: o primeiro dia operacional da janela.
        spans: os turnos previstos da janela, em ordem de início; mais de um dia só quando
            os turnos deles se encostam.
        start: início, inclusivo.
        end: fim, exclusivo.
    """

    first_day: date
    spans: tuple[ShiftSpan, ...]
    start: datetime
    end: datetime


def windows(
    first_day: date, last_day: date, spans: SpansByDay, cutoffs: DayCutoffs, zone: tzinfo
) -> list[DayWindow]:
    """As janelas que cobrem `[first_day, last_day]`, em ordem e sem sobreposição.

    Uma janela pode começar antes ou terminar depois do pedido, quando o turno da ponta encosta
    no do dia vizinho.
    """
    while _touch(first_day - _ONE_DAY, spans):
        first_day -= _ONE_DAY

    found: list[DayWindow] = []
    opening = _boundary(first_day, spans, cutoffs, zone)
    group = [first_day]
    while group[0] <= last_day:
        while _touch(group[-1], spans):
            group.append(group[-1] + _ONE_DAY)
        next_day = group[-1] + _ONE_DAY
        # `max`: um turno que invade o dia seguinte inteiro empurra a fronteira dele também.
        closing = max(opening, _boundary(next_day, spans, cutoffs, zone))
        ordered = sorted(
            (span for day in group for span in spans.get(day, ())),
            key=lambda span: (span.start, span.end),
        )
        found.append(DayWindow(group[0], tuple(ordered), opening, closing))
        opening, group = closing, [next_day]
    return found


def _last_end(day: date, spans: SpansByDay) -> datetime | None:
    return max((span.end for span in spans.get(day, ())), default=None)


def _first_start(day: date, spans: SpansByDay) -> datetime | None:
    return min((span.start for span in spans.get(day, ())), default=None)


def _touch(day: date, spans: SpansByDay) -> bool:
    """Se o primeiro turno do dia seguinte começa quando o último de `day` acaba, ou antes."""
    end, start = _last_end(day, spans), _first_start(day + _ONE_DAY, spans)
    return end is not None and start is not None and start <= end


def _boundary(day: date, spans: SpansByDay, cutoffs: DayCutoffs, zone: tzinfo) -> datetime:
    """A fronteira em que `day` começa: o corte dele, trazido para longe dos turnos vizinhos."""
    cutoff = to_instant(datetime.combine(day, cutoffs.opening(day)), zone)
    end, start = _last_end(day - _ONE_DAY, spans), _first_start(day, spans)
    if end is not None and start is not None and end + _MARGIN > start - _MARGIN:
        return midpoint(end, start)
    if end is not None:
        cutoff = max(cutoff, end + _MARGIN)
    if start is not None:
        cutoff = min(cutoff, start - _MARGIN)
    return cutoff
