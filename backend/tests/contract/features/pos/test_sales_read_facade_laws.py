"""As leis L-SF1 a L-SF6 da fachada que a baixa de estoque (9.6) e o hub consomem."""

import dataclasses
import inspect
import typing
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application import facade as facade_module
from restaurant_hub.features.pos.application.facade import (
    DailyRevenueRecord,
    SalesDayRecord,
    SalesReadFacade,
    SoldProductRecord,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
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


@pytest.fixture
def facade(sales: SalesDayRepository) -> SalesReadFacade:
    return SalesReadFacade(sales)


def test_l_sf1_l_sf3_um_item_por_codigo_exato_com_o_total_do_dia(
    sales: SalesDayRepository, facade: SalesReadFacade
) -> None:
    sales.replace_days(
        T1, U1, [sales_day(D1, sold("1", "0.350", "17.33", "Picanha"), sold("001", "2", "8"))]
    )

    assert facade.find_day("t1", "u1", D1) == SalesDayRecord(
        day=D1,
        imported_at=NOW,
        products=(
            SoldProductRecord("001", "Produto 001", Decimal(2), Decimal(8)),
            SoldProductRecord("1", "Picanha", Decimal("0.350"), Decimal("17.33")),
        ),
    )


def test_l_sf2_nao_importado_e_none_e_sem_venda_e_vazio(
    sales: SalesDayRepository, facade: SalesReadFacade
) -> None:
    sales.replace_days(T1, U1, [SalesDay(D1, SalesSource.SYNC, None, NOW, ())])

    assert facade.find_day("t1", "u1", D1) == SalesDayRecord(D1, NOW, ())
    assert facade.find_day("t1", "u1", D2) is None


def test_l_sf4_substituir_o_dia_troca_tudo_e_o_instante(
    sales: SalesDayRepository, facade: SalesReadFacade
) -> None:
    sales.replace_days(T1, U1, [sales_day(D1, sold("1"), sold("2"))])
    later = NOW + timedelta(microseconds=1)
    sales.replace_days(T1, U1, [sales_day(D1, sold("2", "3", "30"), at=later)])

    assert facade.find_day("t1", "u1", D1) == SalesDayRecord(
        D1, later, (SoldProductRecord("2", "Produto 2", Decimal(3), Decimal(30)),)
    )


def test_l_sf5_nao_cruza_restaurante_nem_unidade(
    sales: SalesDayRepository, facade: SalesReadFacade
) -> None:
    sales.replace_days(T1, U1, [sales_day(D1, sold("1"))])

    for tenant, unit in ((T1, U2), (T2, U1)):
        assert facade.find_day(tenant, unit, D1) is None
        assert facade.list_revenue(tenant, unit, D1, D3) == ()


def test_l_sf6_o_faturamento_por_dia_so_dos_importados(
    sales: SalesDayRepository, facade: SalesReadFacade
) -> None:
    sales.replace_days(
        T1,
        U1,
        [
            sales_day(D3, sold("1", "1", "0.10"), sold("2", "1", "0.20")),
            sales_day(D1, sold("1", "1", "5")),
        ],
    )

    assert facade.list_revenue("t1", "u1", D1, D3) == (
        DailyRevenueRecord(D1, NOW, Decimal(5)),
        DailyRevenueRecord(D3, NOW, Decimal("0.30")),
    )
    assert facade.list_revenue("t1", "u1", D2, D2) == ()


def test_a_fachada_so_fala_primitivo_e_nao_recebe_ator() -> None:
    """Forma do Open Host Service (ADR 3.5.0001): nenhum tipo de pos além dos registros."""
    primitives = {str, bool, date, datetime, Decimal}
    records = {
        value
        for value in vars(facade_module).values()
        if dataclasses.is_dataclass(value) and value.__module__ == facade_module.__name__
    }
    # Os três da venda, o produto do PDV (Stage 10.5) e o pedido de entrega (Stage 12.5).
    assert len(records) == 5  # noqa: PLR2004

    def leaves(annotation: object) -> set[object]:
        inner = typing.get_args(annotation)
        if inner:
            return set().union(*(leaves(item) for item in inner))
        return {annotation} - {type(None), Ellipsis}

    for record in records:
        for hint in typing.get_type_hints(record).values():
            assert leaves(hint) <= primitives | records, record

    methods = {
        name: typing.get_type_hints(method)
        for name, method in inspect.getmembers(SalesReadFacade, inspect.isfunction)
        if not name.startswith("_")
    }
    assert set(methods) == {"find_day", "list_revenue"}
    for hints in methods.values():
        assert "actor" not in hints
        for hint in hints.values():
            assert leaves(hint) <= primitives | records
