"""O corte que encerra o dia de venda, no relógio da unidade."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.inventory.domain.services.sales_day_end import sales_day_end

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("day", "zone", "expected"),
    [
        (date(2026, 12, 27), "America/Sao_Paulo", datetime(2026, 12, 28, 8, tzinfo=UTC)),
        (date(2026, 12, 27), "America/Manaus", datetime(2026, 12, 28, 9, tzinfo=UTC)),
        (date(2026, 12, 31), "UTC", datetime(2027, 1, 1, 5, tzinfo=UTC)),
        # O relógio adianta às 02:00 do dia 8: o corte já é no horário de verão.
        (date(2026, 3, 7), "America/New_York", datetime(2026, 3, 8, 9, tzinfo=UTC)),
        (date(2026, 3, 6), "America/New_York", datetime(2026, 3, 7, 10, tzinfo=UTC)),
    ],
)
def test_o_dia_acaba_as_cinco_da_manha_seguinte_da_unidade(
    day: date, zone: str, expected: datetime
) -> None:
    end = sales_day_end(day, ZoneInfo(zone))

    assert end == expected
    assert end.tzinfo is UTC
