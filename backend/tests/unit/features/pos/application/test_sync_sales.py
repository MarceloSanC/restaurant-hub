"""Sincronizar a venda de uma unidade, sobre os fakes (ADR 10.3.0002)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application.dtos.commands import SyncSalesCommand
from restaurant_hub.features.pos.application.dtos.results import (
    ImportedDayResult,
    SyncSalesResult,
)
from restaurant_hub.features.pos.application.errors import (
    InvalidSyncPeriodError,
    PosConnectionMissingError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from tests.contract.features.pos.support import D1, D2, D3, NOW, T1, U1, sales_day, sold
from tests.fakes.features.pos.in_memory_sales_feed import FeedSale
from tests.fakes.shared.fake_clock import FakeClock
from tests.unit.features.pos.application.support import World

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    world = World()
    world.feed.sales = [
        FeedSale("loja-1", D1, (sold("1", "2", "20"), sold("2", "0.5", "7.5"))),
        FeedSale("loja-1", D1, (sold("1", "1", "10"),)),
        FeedSale("loja-2", D1, (sold("9", "9", "900"),)),
        FeedSale("loja-1", D3, (sold("2", "1", "15"),)),
    ]
    return world


def _sync(world: World, first: date, last: date) -> SyncSalesResult:
    result: SyncSalesResult = world.use_cases()["sync_sales"].execute(
        SyncSalesCommand(world.actor, T1, U1, first, last)
    )
    return result


def _synced(day: date, *products: object, at: datetime = NOW) -> SalesDay:
    return SalesDay(day, SalesSource.SYNC, "ana", at, products)  # type: ignore[arg-type]


def test_grava_cada_dia_da_loja_da_unidade_com_autor_e_origem(world: World) -> None:
    world.feed.refund_count, world.feed.unmatched_sale_count = 2, 1

    result = _sync(world, D1, D3)

    assert result == SyncSalesResult(
        days=(
            ImportedDayResult(D1, replaced=False, product_count=2, amount=Decimal("37.50")),
            ImportedDayResult(D2, replaced=False, product_count=0, amount=Decimal("0.00")),
            ImportedDayResult(D3, replaced=False, product_count=1, amount=Decimal("15.00")),
        ),
        kept_days=(),
        refund_count=2,
        unmatched_sale_count=1,
    )
    assert world.sales.stored == {
        (T1, U1, D1): _synced(D1, sold("1", "3", "30"), sold("2", "0.5", "7.5")),
        (T1, U1, D2): _synced(D2),
        (T1, U1, D3): _synced(D3, sold("2", "1", "15")),
    }
    assert world.feed.calls == [("read_sales", "loja-1", D1, D3, "America/Sao_Paulo")]


def test_sincronizar_de_novo_substitui_e_nao_soma(world: World) -> None:
    _sync(world, D1, D1)
    world.clock.advance(timedelta(hours=1))
    world.feed.sales.append(FeedSale("loja-1", D1, (sold("3", "1", "1"),)))

    result = _sync(world, D1, D1)

    assert [(day.replaced, day.amount) for day in result.days] == [(True, Decimal("38.50"))]
    stored = world.sales.stored[T1, U1, D1]
    assert (len(stored.products), stored.imported_at) == (3, NOW + timedelta(hours=1))


def test_o_dia_do_arquivo_e_substituido_salvo_se_o_pdv_nao_tem_venda(world: World) -> None:
    from_file = sales_day(D2, sold("1", "1", "99"))
    world.sales.replace_days(T1, U1, [sales_day(D1, sold("1")), from_file])

    result = _sync(world, D1, D2)

    assert [(day.day, day.replaced) for day in result.days] == [(D1, True)]
    assert result.kept_days == (D2,)
    assert world.sales.stored[T1, U1, D1].source is SalesSource.SYNC
    assert world.sales.stored[T1, U1, D2] == from_file


def test_o_dia_vazio_do_arquivo_e_o_da_sincronizacao_viram_zero(world: World) -> None:
    world.sales.replace_days(T1, U1, [sales_day(D1), _synced(D2, sold("1"))])
    world.feed.sales = []

    result = _sync(world, D1, D2)

    assert [(day.day, day.replaced) for day in result.days] == [(D1, True), (D2, True)]
    assert result.kept_days == ()
    assert world.sales.stored == {(T1, U1, D1): _synced(D1), (T1, U1, D2): _synced(D2)}


def test_a_falha_do_pdv_deixa_todos_os_dias_como_estavam(world: World) -> None:
    _sync(world, D1, D2)
    before = dict(world.sales.stored)
    world.feed.failure = SalesFeedUnavailableError("fora do ar")

    with pytest.raises(SalesFeedUnavailableError):
        _sync(world, D1, D3)
    assert world.sales.stored == before


def test_a_loja_que_sumiu_da_conta_nao_vira_dia_sem_venda(world: World) -> None:
    world.feed.shops.clear()

    with pytest.raises(SalesFeedShopNotFoundError):
        _sync(world, D1, D1)
    assert world.sales.stored == {}


def test_sem_chave_ou_sem_loja_o_pdv_nao_e_chamado(world: World) -> None:
    world.links.delete(T1, U1)
    with pytest.raises(UnitNotLinkedError):
        _sync(world, D1, D1)
    world.credentials.delete(T1)
    with pytest.raises(PosConnectionMissingError):
        _sync(world, D1, D1)
    assert world.feed.calls == []


_TODAY = date(2026, 12, 28)


@pytest.mark.parametrize(
    ("first", "last", "reason"),
    [
        (D2, D1, "o fim é anterior ao começo"),
        (D1, D1 + timedelta(days=7), "passa de 7 dias"),
        (_TODAY, _TODAY + timedelta(days=1), "ainda não começou"),
        (date(1999, 12, 31), date(2000, 1, 1), "anterior a 2000"),
        (date.min, date.max, "passa de 7 dias"),
    ],
)
def test_periodo_que_nao_se_sincroniza(world: World, first: date, last: date, reason: str) -> None:
    with pytest.raises(InvalidSyncPeriodError, match=reason):
        _sync(world, first, last)
    assert world.feed.calls == []


def test_sete_dias_ate_hoje_e_o_primeiro_dia_aceito(world: World) -> None:
    assert len(_sync(world, _TODAY - timedelta(days=6), _TODAY).days) == 7  # noqa: PLR2004
    assert len(_sync(world, date(2000, 1, 1), date(2000, 1, 1)).days) == 1


def test_hoje_e_o_dia_no_fuso_da_unidade(world: World) -> None:
    world.clock = FakeClock(
        datetime(2026, 12, 28, 2, 59, tzinfo=UTC)
    )  # 23h59 do dia 27 em São Paulo
    with pytest.raises(InvalidSyncPeriodError):
        _sync(world, _TODAY, _TODAY)

    world.clock = FakeClock(datetime(2026, 12, 28, 3, 0, tzinfo=UTC))
    assert [day.day for day in _sync(world, _TODAY, _TODAY).days] == [_TODAY]
