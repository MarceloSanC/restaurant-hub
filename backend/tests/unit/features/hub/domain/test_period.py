"""O período dos painéis."""

from datetime import date, timedelta

import pytest

from restaurant_hub.features.hub.domain.exceptions.errors import InvalidHubPeriodError
from restaurant_hub.features.hub.domain.value_objects import period
from restaurant_hub.features.hub.domain.value_objects.period import MAX_DAYS, HubPeriod
from restaurant_hub.features.timeclock.application.use_cases import get_attendance

pytestmark = pytest.mark.unit

DAY = date(2026, 12, 21)


@pytest.mark.parametrize(
    ("first", "last", "reason"),
    [
        (DAY, DAY - timedelta(1), "depois do último"),
        (DAY, DAY + timedelta(MAX_DAYS), "42 dias"),
        (date(1999, 12, 31), date(2000, 1, 1), "2000 a 2100"),
        (date(2100, 12, 31), date(2101, 1, 1), "2000 a 2100"),
    ],
)
def test_periodo_recusado(first: date, last: date, reason: str) -> None:
    with pytest.raises(InvalidHubPeriodError, match=reason):
        HubPeriod(first, last)


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (DAY, DAY + timedelta(MAX_DAYS - 1)),
        (date(2000, 1, 1), date(2000, 1, 1)),
        (date(2100, 12, 31), date(2100, 12, 31)),
    ],
)
def test_as_pontas_aceitas_e_os_dias(first: date, last: date) -> None:
    days = HubPeriod(first, last).days

    assert (days[0], days[-1]) == (first, last)
    assert len(days) == (last - first).days + 1


def test_os_limites_sao_os_do_ponto_que_o_hub_le() -> None:
    """Um período que o hub aceita e o ponto recusa sairia como erro de outro BC."""
    assert (MAX_DAYS, period.FIRST_YEAR, period.LAST_YEAR) == (
        get_attendance.MAX_DAYS,
        get_attendance._FIRST_YEAR,
        get_attendance._LAST_YEAR,
    )
