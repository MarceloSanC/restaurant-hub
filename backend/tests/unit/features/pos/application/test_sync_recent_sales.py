"""A sincronização agendada, sobre os fakes (ADR 10.4.0001)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from restaurant_hub.features.pos.application.dtos.commands import SyncRecentSalesCommand
from restaurant_hub.features.pos.application.dtos.results import LinkedUnitResult, SyncSalesResult
from restaurant_hub.features.pos.application.errors import (
    PosConnectionMissingError,
    SalesFeedUnavailableError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from tests.contract.features.pos.support import NOW, T1, T2, U1, U2, sales_day, sold
from tests.fakes.features.pos.in_memory_sales_feed import FeedSale
from tests.fakes.shared.fake_clock import FakeClock
from tests.unit.features.pos.application.support import World

pytestmark = pytest.mark.unit

# `NOW` é 28/12/2026 às 6h30 em São Paulo.
_LAST = date(2026, 12, 27)
_FIRST = date(2026, 12, 21)
_WEEK = [_FIRST + timedelta(days=offset) for offset in range(7)]


def _sync(world: World) -> SyncSalesResult:
    result: SyncSalesResult = world.use_cases()["sync_recent_sales"].execute(
        SyncRecentSalesCommand(world.actor, T1, U1)
    )
    return result


def test_grava_a_semana_ate_ontem_sem_autor() -> None:
    world = World()
    world.feed.sales = [
        FeedSale("loja-1", day, (sold("1"),))
        for day in (_FIRST - timedelta(days=1), _FIRST, _LAST, _LAST + timedelta(days=1))
    ]

    result = _sync(world)

    assert [day.day for day in result.days] == _WEEK
    assert world.feed.calls == [("read_sales", "loja-1", _FIRST, _LAST, "America/Sao_Paulo")]
    assert world.sales.stored == {
        (T1, U1, day): SalesDay(
            day, SalesSource.SYNC, None, NOW, (sold("1"),) if day in {_FIRST, _LAST} else ()
        )
        for day in _WEEK
    }


def test_ontem_e_o_do_fuso_da_unidade() -> None:
    world = World()
    # 23h59 do dia 27 em São Paulo: o dia 27 ainda não acabou.
    world.clock = FakeClock(datetime(2026, 12, 28, 2, 59, tzinfo=UTC))

    assert _sync(world).days[-1].day == date(2026, 12, 26)


def test_a_venda_do_arquivo_nunca_e_trocada() -> None:
    world = World()
    from_file = sales_day(_LAST, sold("1", "1", "99"))
    empty_file = sales_day(_FIRST)
    world.sales.replace_days(T1, U1, [from_file, empty_file])
    world.feed.sales = [FeedSale("loja-1", day, (sold("2"),)) for day in (_FIRST, _LAST)]

    result = _sync(world)

    assert result.kept_days == (_LAST,)
    assert world.sales.stored[T1, U1, _LAST] == from_file
    # O dia que o arquivo deixou zerado não tem venda a perder.
    assert world.sales.stored[T1, U1, _FIRST].source is SalesSource.SYNC


def test_todos_os_dias_do_arquivo_nada_a_gravar() -> None:
    world = World()
    world.sales.replace_days(T1, U1, [sales_day(day, sold("1")) for day in _WEEK])
    before = dict(world.sales.stored)

    result = _sync(world)

    assert (result.days, list(result.kept_days)) == ((), _WEEK)
    assert world.sales.stored == before


def test_rodar_de_novo_corrige_o_dia_sem_somar() -> None:
    world = World()
    world.feed.sales = [FeedSale("loja-1", _LAST, (sold("1", "2", "20"),))]
    _sync(world)
    world.feed.sales = [FeedSale("loja-1", _LAST, (sold("1", "1", "10"),))]

    _sync(world)

    assert world.sales.stored[T1, U1, _LAST].products == (sold("1", "1", "10"),)


def test_a_falha_do_pdv_nao_grava_nada() -> None:
    world = World()
    world.feed.failure = SalesFeedUnavailableError("fora do ar")

    with pytest.raises(SalesFeedUnavailableError):
        _sync(world)
    assert world.sales.stored == {}


def test_sem_loja_ou_sem_chave_o_pdv_nao_e_chamado() -> None:
    world = World()
    world.links.delete(T1, U1)
    with pytest.raises(UnitNotLinkedError):
        _sync(world)
    world.credentials.delete(T1)
    with pytest.raises(PosConnectionMissingError):
        _sync(world)
    assert world.feed.calls == []


def test_as_unidades_ligadas_de_todos_os_restaurantes() -> None:
    world = World()
    world.links.save(T2, ShopLink(U2, "loja-9", "Outra", "caio", NOW))

    assert world.use_cases()["list_linked_units"].execute() == (
        LinkedUnitResult(T1, U1),
        LinkedUnitResult(T2, U2),
    )
