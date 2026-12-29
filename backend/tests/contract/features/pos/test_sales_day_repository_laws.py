"""As leis L-SD1 a L-SD7, contra o fake e o Postgres; a L-SD4 é provada com threads no adapter."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
    SalesDayTotal,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from tests.contract.features.pos.support import (
    D1,
    D2,
    D3,
    NOW,
    T1,
    T2,
    U1,
    U2,
    sales_day,
    sold,
)

pytestmark = pytest.mark.contract


def test_l_sd6_o_dia_volta_como_foi_gravado_e_em_ordem_de_codigo(
    sales: SalesDayRepository,
) -> None:
    products = (
        sold("b", "0.350", "17.33", "Picanha à la carte"),
        sold("10", "2", "0"),
        sold("=1+1", "999999.999", "99999999.99", "+ Bacon"),
        sold("B", "3", "0.10"),
        sold("001", "1", "0.20"),
    )
    sales.replace_days(T1, U1, [sales_day(D1, *products)])

    found = sales.find_day(T1, U1, D1)

    # A ordem é por codepoint: dígito, `=`, maiúscula, minúscula.
    ordered = (products[4], products[1], products[2], products[3], products[0])
    assert found == sales_day(D1, *ordered)
    assert found is not None
    assert [str(p.quantity.value) for p in found.products[-1:]] == ["0.350"]
    assert found.amount == Decimal("100000017.62")


def test_l_sd1_l_sd5_gravar_de_novo_substitui_o_dia_inteiro(sales: SalesDayRepository) -> None:
    first = sales.replace_days(
        T1, U1, [sales_day(D1, sold("1", "5", "50"), sold("2")), sales_day(D2, sold("1"))]
    )
    later = NOW + timedelta(hours=1)
    again = sales_day(D1, sold("1", "7", "70"), sold("3"), at=later, by="bia")
    second = sales.replace_days(T1, U1, [again, sales_day(D3, sold("9"))])

    assert (first, second) == (frozenset(), frozenset({D1}))
    assert sales.find_day(T1, U1, D1) == again
    assert sales.find_day(T1, U1, D2) == sales_day(D2, sold("1"))


def test_l_sd2_outra_unidade_e_outro_restaurante_ficam_como_estavam(
    sales: SalesDayRepository,
) -> None:
    for tenant, unit, amount in ((T1, U1, "1"), (T1, U2, "2"), (T2, U1, "3")):
        assert sales.replace_days(tenant, unit, [sales_day(D1, sold("1", "1", amount))]) == set()

    sales.replace_days(T1, U1, [sales_day(D1, sold("1", "1", "9"))])

    totals = [
        sales.list_totals(tenant, unit, D1, D1)[0].amount
        for tenant, unit in ((T1, U1), (T1, U2), (T2, U1))
    ]
    assert totals == [Decimal(9), Decimal(2), Decimal(3)]
    assert sales.find_day(T2, U2, D1) is None


def test_l_sd3_um_dia_que_nao_grava_desfaz_o_lote(sales: SalesDayRepository) -> None:
    sales.replace_days(T1, U1, [sales_day(D1, sold("1", "1", "5"))])

    with pytest.raises(Exception):  # noqa: B017 — o tipo é de cada implementação
        sales.replace_days(
            T1,
            U1,
            [sales_day(D1, sold("2")), sales_day(D2, sold("1")), sales_day(D2, sold("2"))],
        )

    assert sales.find_day(T1, U1, D1) == sales_day(D1, sold("1", "1", "5"))
    assert sales.find_day(T1, U1, D2) is None


def test_l_sd1_l_sd6_l_sd7_dia_sem_venda_nao_e_dia_sem_importacao(
    sales: SalesDayRepository,
) -> None:
    empty = SalesDay(D1, SalesSource.SYNC, None, NOW, ())
    sales.replace_days(T1, U1, [sales_day(D1, sold("1"))])
    assert sales.replace_days(T1, U1, [empty]) == {D1}

    assert sales.find_day(T1, U1, D1) == empty
    assert sales.find_day(T1, U1, D2) is None
    totals = sales.list_totals(T1, U1, D1, D2)
    assert totals == (SalesDayTotal(D1, SalesSource.SYNC, NOW, 0, Decimal(0)),)
    assert str(totals[0].amount) == "0.00"


def test_l_sd7_o_intervalo_inclui_as_pontas_em_ordem_de_dia(sales: SalesDayRepository) -> None:
    days = [date(2026, 11, 30), D1, D2, date(2026, 12, 31), date(2027, 1, 1)]
    late = NOW + timedelta(days=30)
    sales.replace_days(
        T1,
        U1,
        [
            sales_day(day, sold("1", "1", "0.10"), sold("2", "1", "0.20"), at=late)
            for day in reversed(days)
        ],
    )

    totals = sales.list_totals(T1, U1, D1, date(2026, 12, 31))

    assert totals == tuple(
        SalesDayTotal(day, SalesSource.FILE, late, 2, Decimal("0.30")) for day in days[1:4]
    )
    assert sales.list_totals(T1, U1, D2, D1) == ()


def test_lote_vazio_nao_grava_nada(sales: SalesDayRepository) -> None:
    assert sales.replace_days(T1, U1, []) == frozenset()
    assert sales.list_totals(T1, U1, date.min, date.max) == ()
