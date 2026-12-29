"""Importar, ler o dia e ler o mês, sobre os fakes."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application.dtos.commands import ImportSalesFileCommand
from restaurant_hub.features.pos.application.dtos.queries import (
    ReadSalesDayQuery,
    ReadSalesMonthQuery,
)
from restaurant_hub.features.pos.application.dtos.results import (
    ImportedDayResult,
    ImportSalesFileResult,
    SalesDayResult,
    SalesDayTotalResult,
    SalesMonthResult,
    SoldProductResult,
)
from restaurant_hub.features.pos.application.errors import (
    SalesDayNotFoundError,
    SalesFileRejectedError,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from tests.contract.features.pos.support import D1, D2, NOW, T1, U1, sales_day, sold
from tests.unit.features.pos.application.support import World, sheet

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    return World()


def _import(world: World, *lines: str) -> ImportSalesFileResult:
    command = ImportSalesFileCommand(world.actor, T1, U1, sheet(*lines))
    result: ImportSalesFileResult = world.use_cases()["import_sales_file"].execute(command)
    return result


def test_cada_dia_do_arquivo_e_gravado_com_autor_e_instante(world: World) -> None:
    result = _import(
        world, "02/12/2026;1;A;1;5", "01/12/2026;1;A;2;10,10", "01/12/2026;2;B;0,5;0,20"
    )

    assert result.days == (
        ImportedDayResult(D1, replaced=False, product_count=2, amount=Decimal("10.30")),
        ImportedDayResult(D2, replaced=False, product_count=1, amount=Decimal("5.00")),
    )
    assert world.sales.stored == {
        (T1, U1, D1): sales_day(D1, sold("1", "2", "10.10", "A"), sold("2", "0.5", "0.20", "B")),
        (T1, U1, D2): sales_day(D2, sold("1", "1", "5", "A")),
    }


def test_reimportar_substitui_e_avisa(world: World) -> None:
    _import(world, "01/12/2026;1;A;2;10", "01/12/2026;2;B;1;1", "02/12/2026;1;A;1;5")
    world.clock.advance(timedelta(hours=1))

    result = _import(world, "01/12/2026;1;A;3;15", "03/12/2026;1;A;1;1")

    assert [(day.day.day, day.replaced) for day in result.days] == [(1, True), (3, False)]
    replaced = world.sales.stored[T1, U1, D1]
    assert replaced == sales_day(D1, sold("1", "3", "15", "A"), at=NOW + timedelta(hours=1))
    assert world.sales.stored[T1, U1, D2].amount == Decimal(5)


def test_uma_linha_invalida_nao_deixa_nada_gravado(world: World) -> None:
    _import(world, "01/12/2026;1;A;2;10")
    before = dict(world.sales.stored)

    with pytest.raises(SalesFileRejectedError):
        _import(world, "01/12/2026;1;A;9;90", "02/12/2026;1;A;9;90", "02/12/2026;2;B;x;90")

    assert world.sales.stored == before


def test_o_command_nao_mostra_o_arquivo_no_repr(world: World) -> None:
    assert "Maria" not in repr(ImportSalesFileCommand(world.actor, T1, U1, b"Maria"))


def test_o_dia_por_produto(world: World) -> None:
    _import(world, "01/12/2026;2;B;0,5;0,20", "01/12/2026;1;A;2;10")

    result = world.use_cases()["read_sales_day"].execute(ReadSalesDayQuery(world.actor, T1, U1, D1))

    assert result == SalesDayResult(
        day=D1,
        source="file",
        imported_by="ana",
        imported_at=NOW,
        amount=Decimal("10.20"),
        products=(
            SoldProductResult("1", "A", Decimal(2), Decimal(10)),
            SoldProductResult("2", "B", Decimal("0.5"), Decimal("0.20")),
        ),
    )


def test_o_dia_diz_o_nome_de_quem_importou(world: World) -> None:
    _import(world, "01/12/2026;1;A;2;10")
    world.authors.set_name(T1, "ana", "Ana")

    result = world.use_cases()["read_sales_day"].execute(ReadSalesDayQuery(world.actor, T1, U1, D1))

    assert (result.imported_by, result.imported_by_name) == ("ana", "Ana")


def test_a_importacao_agendada_nao_tem_nome_a_procurar(world: World) -> None:
    world.sales.replace_days(T1, U1, [SalesDay(D1, SalesSource.SYNC, None, NOW, ())])

    result = world.use_cases()["read_sales_day"].execute(ReadSalesDayQuery(world.actor, T1, U1, D1))

    assert (result.imported_by, result.imported_by_name) == (None, None)
    assert world.authors.asked == []


def test_o_dia_que_ninguem_importou(world: World) -> None:
    with pytest.raises(SalesDayNotFoundError, match="2026-12-01"):
        world.use_cases()["read_sales_day"].execute(ReadSalesDayQuery(world.actor, T1, U1, D1))


@pytest.mark.parametrize(
    ("month", "last"), [(date(2024, 2, 15), 29), (date(2026, 2, 1), 28), (date(2025, 12, 31), 31)]
)
def test_o_mes_vai_do_dia_1_ao_ultimo(world: World, month: date, last: int) -> None:
    first = month.replace(day=1)
    end = month.replace(day=last)
    days = [first - timedelta(days=1), first, end, end + timedelta(days=1)]
    world.sales.replace_days(T1, U1, [sales_day(day, sold("1", "1", "0.10")) for day in days])

    result = world.use_cases()["read_sales_month"].execute(
        ReadSalesMonthQuery(world.actor, T1, U1, month)
    )

    assert result == SalesMonthResult(
        first_day=first,
        amount=Decimal("0.20"),
        days=tuple(
            SalesDayTotalResult(day, "file", NOW, 1, Decimal("0.10")) for day in (first, end)
        ),
    )


def test_o_mes_sem_importacao_e_vazio(world: World) -> None:
    result = world.use_cases()["read_sales_month"].execute(
        ReadSalesMonthQuery(world.actor, T1, U1, D1)
    )

    assert (str(result.amount), result.days) == ("0.00", ())
