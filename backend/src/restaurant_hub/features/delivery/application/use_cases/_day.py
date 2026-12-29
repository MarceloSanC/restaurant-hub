"""O dia pedido, ou hoje, e o intervalo dele no relógio da unidade — comum às duas listas."""

from datetime import date, datetime, tzinfo
from typing import Final

from restaurant_hub.features.delivery.application.errors import InvalidDeliveryDayError
from restaurant_hub.features.delivery.domain.services.unit_day import day_bounds, day_of

# Quantas entregas, ou saídas, de dias anteriores a lista de hoje traz: as mais recentes. O que foi
# esquecido há mais tempo não enche a lista, mas entra no total (ADR 12.2.0001, nota da #440).
MAX_OPEN_FROM_PREVIOUS_DAYS: Final = 50


def day_window(day: date | None, zone: tzinfo, now: datetime) -> tuple[date, datetime, datetime]:
    """O dia, o começo dele e o do seguinte.

    Raises:
        InvalidDeliveryDayError: dia na ponta do calendário.
    """
    chosen = day if day is not None else day_of(now, zone)
    try:
        start, end = day_bounds(chosen, zone)
    except OverflowError as error:
        raise InvalidDeliveryDayError from error
    return chosen, start, end


def is_today(day: date, zone: tzinfo, now: datetime) -> bool:
    """O dia corrente da unidade, em que a lista traz também o que ficou aberto antes."""
    return day == day_of(now, zone)
