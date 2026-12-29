"""O dia pedido, ou hoje, e o intervalo dele no relógio da unidade — comum às duas listas."""

from datetime import date, datetime, tzinfo

from restaurant_hub.features.delivery.application.errors import InvalidDeliveryDayError
from restaurant_hub.features.delivery.domain.services.unit_day import day_bounds, day_of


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
