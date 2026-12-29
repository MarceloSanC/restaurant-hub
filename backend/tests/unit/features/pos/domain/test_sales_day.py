"""O dia de venda: total, data, autoria e um item por código."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSalesDayError
from tests.contract.features.pos.support import D1, NOW, sales_day, sold

pytestmark = pytest.mark.unit


def test_o_faturamento_e_a_soma_exata() -> None:
    assert sales_day(D1, *(sold(str(n), "1", "0.10") for n in range(3))).amount == Decimal("0.30")
    assert str(sales_day(D1).amount) == "0.00"


@pytest.mark.parametrize(
    ("day", "reason"),
    [
        (date(2000, 1, 1), None),
        (date(1999, 12, 31), "anterior a 2000"),
        (date(26, 12, 1), "anterior a 2000"),
        (date(2026, 12, 29), None),
        (date(2026, 12, 30), "futuro"),
    ],
)
def test_a_data_aceita_ate_onde_ja_e_o_dia_seguinte(day: date, reason: str | None) -> None:
    """Às 10h UTC do dia 28 já é dia 29 em UTC+14, e ainda não é dia 30 em lugar nenhum."""
    at = datetime(2026, 12, 28, 10, tzinfo=UTC)
    if reason is None:
        assert sales_day(day, at=at).day == day
        return
    with pytest.raises(InvalidSalesDayError, match=reason):
        sales_day(day, at=at)


def test_um_minuto_antes_o_dia_seguinte_ainda_e_futuro() -> None:
    with pytest.raises(InvalidSalesDayError, match="futuro"):
        sales_day(date(2026, 12, 29), at=datetime(2026, 12, 28, 9, 59, tzinfo=UTC))


def test_produto_repetido_e_recusado_pelo_codigo_exato() -> None:
    assert len(sales_day(D1, sold("1"), sold("01"), sold("a"), sold("A")).products) == 4  # noqa: PLR2004
    with pytest.raises(InvalidSalesDayError, match="repetido"):
        sales_day(D1, sold("1", name="X"), sold("1", name="Y"))


@pytest.mark.parametrize("author", [None, ""])
def test_so_a_fonte_automatica_dispensa_o_autor(author: str | None) -> None:
    assert SalesDay(D1, SalesSource.SYNC, author, NOW, ()).imported_by == author
    with pytest.raises(InvalidSalesDayError, match="quem a enviou"):
        SalesDay(D1, SalesSource.FILE, author, NOW, ())


@pytest.mark.parametrize("tz", [None, timezone(timedelta(hours=-3))])
def test_o_instante_e_em_utc(tz: timezone | None) -> None:
    with pytest.raises(InvalidSalesDayError, match="UTC"):
        sales_day(D1, at=NOW.replace(tzinfo=tz))
