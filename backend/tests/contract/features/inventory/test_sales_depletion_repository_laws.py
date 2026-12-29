"""As leis L-SX1 a L-SX6 do `SalesDepletionRepository`, contra o fake e o Postgres.

A metade concorrente de L-SX1 só o banco prova: `test_sales_depletion_concurrency.py`.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DayLedgers,
    DepletedDay,
    SalesDayAddress,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.sales_support import DAY, STAMP, consumption, deplete, ids
from tests.contract.features.inventory.support import (
    T1,
    T2,
    U1,
    U2,
    at,
    count,
    ingredient,
    kg,
    receive,
)

pytestmark = pytest.mark.contract


class _Recusa(Exception):
    pass


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def _saldos(world: World, tenant: TenantId = T1, unit: UnitId = U1) -> dict[str, Decimal]:
    return {str(id_): saldo for id_, saldo in world.entries.list_balances(tenant, unit).items()}


def test_l_sx1_refazer_parte_do_que_o_dia_ja_baixou(world: World) -> None:
    receive(world.entries, at("i1"), "10")
    depois = replace(STAMP, recorded_by="bia", recorded_at=STAMP.recorded_at + timedelta(hours=1))

    primeira = deplete(world.depletions, ("i1", "2.5"), ("i2", "0.125"))
    igual = deplete(world.depletions, ("i1", "2.5"), ("i2", "0.125"), stamp=depois)
    refeita = deplete(world.depletions, ("i1", "3"), ("i2", "0.125"), stamp=depois)

    assert primeira.depletion == SalesDepletion(DAY, 1, STAMP.recorded_at, STAMP)
    assert (igual.depletion, igual.entries) == (primeira.depletion, ())
    assert refeita.depletion == SalesDepletion(DAY, 2, STAMP.recorded_at, depois)
    assert _saldos(world) == {"i1": Decimal(7), "i2": Decimal("-0.125")}
    livro = world.entries.list_entries(at("i1"), before=None, limit=10)
    assert [(e.number, e.kind, e.delta, e.sales, e.reverses) for e in livro] == [
        (4, EntryKind.SALE, Decimal(-3), SalesDayOrigin(DAY.day, 2), None),
        (3, EntryKind.REVERSAL, Decimal("2.5"), None, 2),
        (2, EntryKind.SALE, Decimal("-2.5"), SalesDayOrigin(DAY.day, 1), None),
        (1, EntryKind.RECEIPT, Decimal(10), None, None),
    ]


def test_l_sx2_se_a_decisao_levanta_nada_e_gravado(world: World) -> None:
    def recusa(depletion: SalesDepletion | None, ledgers: DayLedgers) -> DepletedDay:
        raise _Recusa

    with pytest.raises(_Recusa):
        world.depletions.replace_day(DAY, ids("i1"), recusa)

    assert world.depletions.find_day(DAY, frozenset()) == (None, {})
    assert _saldos(world) == {}


def test_l_sx2_o_dia_sem_nada_a_baixar_tambem_fica_registrado(world: World) -> None:
    deplete(world.depletions)

    assert world.depletions.find_day(DAY, frozenset()) == (
        SalesDepletion(DAY, 1, STAMP.recorded_at, STAMP),
        {},
    )


def test_l_sx3_vem_o_livro_do_pedido_e_o_do_que_o_dia_ja_baixou(world: World) -> None:
    deplete(world.depletions, ("i1", "2"))
    count(world.entries, at("i1"), "5")
    count(world.entries, at("i2"), "7")

    _, livros = world.depletions.find_day(DAY, ids("i2"))

    assert set(livros) == {"i1", "i2"}
    um, dois = livros[IngredientId("i1")], livros[IngredientId("i2")]
    assert (um.position.balance, um.position.last_number) == (Decimal(5), 2)
    assert um.depletion is not None
    assert (um.depletion.entry.number, um.depletion.entry.delta) == (1, Decimal(-2))
    assert (um.depletion.reversed, um.depletion.counted_after) == (False, True)
    assert um.last_counted_at == dois.last_counted_at == STAMP.recorded_at
    assert (dois.position.balance, dois.depletion) == (Decimal(7), None)


def test_l_sx3_vem_o_ultimo_lancamento_do_dia_e_a_ultima_contagem(world: World) -> None:
    tarde = replace(STAMP, recorded_at=datetime(2026, 12, 29, 10, tzinfo=UTC))
    count(world.entries, at("i1"), "5")
    deplete(world.depletions, ("i1", "2"))
    deplete(world.depletions, ("i1", "3"))
    deplete(world.depletions)
    _, livros = world.depletions.find_day(DAY, frozenset())
    ultimo = livros[IngredientId("i1")].depletion
    assert ultimo is not None
    assert (ultimo.entry.number, ultimo.reversed, ultimo.counted_after) == (4, True, False)

    world.entries.record(at("i1"), lambda position: position.count(kg("9"), tarde))
    _, livros = world.depletions.find_day(DAY, ids("i1"))
    assert livros[IngredientId("i1")].last_counted_at == tarde.recorded_at


def test_l_sx4_insumo_que_nao_existe_recusa_o_dia_inteiro(world: World) -> None:
    for alheio in ("nada", "x1"):
        with pytest.raises(IngredientNotFoundError):
            deplete(world.depletions, ("i1", "1"), (alheio, "1"))

    assert _saldos(world) == {}
    assert world.depletions.find_day(DAY, frozenset()) == (None, {})


def test_l_sx5_a_leitura_ve_o_mesmo_que_a_gravacao_e_nao_grava(world: World) -> None:
    deplete(world.depletions, ("i1", "2"))
    vistos = []

    def espia(depletion: SalesDepletion | None, ledgers: DayLedgers) -> DepletedDay:
        vistos.append((depletion, dict(ledgers)))
        return consumption(("i1", "2")).deplete(depletion, ledgers, STAMP)

    lido = world.depletions.find_day(DAY, ids("i2"))
    world.depletions.replace_day(DAY, ids("i2"), espia)

    assert vistos == [(lido[0], dict(lido[1]))]
    assert _saldos(world) == {"i1": Decimal(-2)}


def test_l_sx6_outro_dia_outra_unidade_e_outro_restaurante_nao_se_misturam(world: World) -> None:
    vizinhos = (
        replace(DAY, day=date(2026, 12, 26)),
        replace(DAY, unit_id=U2),
        SalesDayAddress(T2, U1, DAY.day),
    )
    deplete(world.depletions, ("i1", "2"))
    for vizinho in vizinhos:
        assert world.depletions.find_day(vizinho, frozenset()) == (None, {})
        insumo = "x1" if vizinho.tenant_id == T2 else "i1"
        deplete(world.depletions, (insumo, "1"), day=vizinho)

    deplete(world.depletions, ("i1", "5"))

    assert _saldos(world) == {"i1": Decimal(-6)}
    assert _saldos(world, unit=U2) == {"i1": Decimal(-1)}
    assert _saldos(world, tenant=T2) == {"x1": Decimal(-1)}
    for vizinho in vizinhos:
        registro, livros = world.depletions.find_day(vizinho, frozenset())
        assert registro is not None
        assert registro.revision == 1
        assert [livro.active.entry.delta for livro in livros.values() if livro.active] == [-1]
