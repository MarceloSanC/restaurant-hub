"""As leis L-SE1 a L-SE6 e L-SE8 do `StockEntryRepository`, contra o fake e o Postgres.

A metade concorrente de L-SE1 e de L-SE8 só o banco prova: `test_stock_ledger_concurrency.py`.
"""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    StockEntryNotFoundError,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryAlreadyReversedError,
    EntryPrecedesCountError,
)
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.support import (
    STAMP,
    T1,
    T2,
    U1,
    U2,
    at,
    count,
    ingredient,
    lose,
    receive,
    reverse,
)

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def test_l_se1_cada_lancamento_parte_do_saldo_que_o_anterior_deixou(world: World) -> None:
    recebido = receive(world.entries, at("i1"), "10.125")
    perdido = lose(world.entries, at("i1"), "12")
    contado = count(world.entries, at("i1"), "3.5")

    assert [(e.number, e.delta, e.balance_after) for e in (recebido, perdido, contado)] == [
        (1, Decimal("10.125"), Decimal("10.125")),
        (2, Decimal(-12), Decimal("-1.875")),
        (3, Decimal("5.375"), Decimal("3.5")),
    ]


def test_l_se1_o_gravado_volta_inteiro(world: World) -> None:
    receive(world.entries, at("i1"), "10.125")
    estorno = reverse(world.entries, at("i1"), 1)

    lidos = world.entries.list_entries(at("i1"), before=None, limit=10)

    assert lidos[0] == estorno
    primeiro = lidos[1]
    assert (primeiro.address, primeiro.number, primeiro.kind) == (at("i1"), 1, EntryKind.RECEIPT)
    assert (primeiro.delta, primeiro.balance_after) == (Decimal("10.125"), Decimal("10.125"))
    assert (primeiro.stamp, primeiro.reverses) == (STAMP, None)
    assert (estorno.number, estorno.kind, estorno.reverses) == (2, EntryKind.REVERSAL, 1)


def test_l_se1_se_a_decisao_levanta_nada_e_gravado(world: World) -> None:
    class Recusa(Exception):
        pass

    def recusa(position: StockPosition) -> StockEntry:
        raise Recusa

    receive(world.entries, at("i1"), "1")
    with pytest.raises(Recusa):
        world.entries.record(at("i1"), recusa)

    assert receive(world.entries, at("i1"), "1").number == 2  # noqa: PLR2004


def test_l_se2_enderecos_diferentes_nao_se_misturam(world: World) -> None:
    receive(world.entries, at("i1"), "1")
    receive(world.entries, at("i1"), "1")
    outros = [
        receive(world.entries, endereco, "5")
        for endereco in (at("i2"), at("i1", U2), at("x1", U1, T2))
    ]

    assert [(e.number, e.balance_after) for e in outros] == [(1, Decimal(5))] * 3
    assert len(world.entries.list_entries(at("i1"), before=None, limit=10)) == 2  # noqa: PLR2004


def test_l_se3_a_decisao_recebe_o_que_aconteceu_depois_do_alvo(world: World) -> None:
    vistos: list[EntryHistory] = []

    def espia(position: StockPosition, history: EntryHistory) -> StockEntry:
        vistos.append(history)
        return position.reverse(history, STAMP)

    count(world.entries, at("i1"), "1")  # antes do alvo: não conta como "depois"
    receive(world.entries, at("i1"), "10")
    receive(world.entries, at("i1"), "20")
    count(world.entries, at("i2"), "7")  # outro insumo: não conta
    world.entries.record_reversal(at("i1"), 3, espia)
    with pytest.raises(EntryAlreadyReversedError):
        world.entries.record_reversal(at("i1"), 3, espia)
    world.entries.record_reversal(at("i1"), 2, espia)
    receive(world.entries, at("i1"), "4")
    count(world.entries, at("i1"), "4")
    with pytest.raises(EntryPrecedesCountError):
        world.entries.record_reversal(at("i1"), 6, espia)

    assert [(h.entry.number, h.reversed, h.counted_after) for h in vistos] == [
        (3, False, False),
        (3, True, False),
        (2, False, False),
        (6, False, True),
    ]
    assert world.entries.list_balances(T1, U1)[at("i1").ingredient_id] == Decimal(4)


def test_l_se3_o_alvo_e_do_endereco(world: World) -> None:
    receive(world.entries, at("i1"), "10")

    for endereco, numero in ((at("i1"), 2), (at("i2"), 1), (at("i1", U2), 1)):
        with pytest.raises(StockEntryNotFoundError):
            reverse(world.entries, endereco, numero)


def test_l_se4_insumo_inexistente_ou_alheio_nao_recebe_lancamento(world: World) -> None:
    for endereco in (at("nada"), at("x1"), at("i1", U1, T2)):
        with pytest.raises(IngredientNotFoundError):
            receive(world.entries, endereco, "1")

    assert dict(world.entries.list_balances(T2, U1)) == {}


def test_l_se5_o_saldo_e_o_do_ultimo_lancamento_de_cada_insumo(world: World) -> None:
    receive(world.entries, at("i1"), "10")
    lose(world.entries, at("i1"), "4")
    count(world.entries, at("i2"), "0")
    receive(world.entries, at("i1", U2), "99")
    receive(world.entries, at("x1", U1, T2), "77")

    assert dict(world.entries.list_balances(T1, U1)) == {"i1": Decimal(6), "i2": Decimal(0)}
    assert dict(world.entries.list_balances(T1, U2)) == {"i1": Decimal(99)}


def test_l_se6_o_historico_vem_do_mais_recente_em_paginas(world: World) -> None:
    for _ in range(5):
        receive(world.entries, at("i1"), "1")

    def numeros(before: int | None, limit: int) -> list[int]:
        return [e.number for e in world.entries.list_entries(at("i1"), before=before, limit=limit)]

    assert numeros(None, 2) == [5, 4]
    assert numeros(4, 2) == [3, 2]
    assert numeros(2, 2) == [1]
    assert numeros(1, 2) == []


def test_l_se8_a_chave_repetida_devolve_o_gravado_sem_lancar_nem_avisar(world: World) -> None:
    primeiro = receive(world.entries, at("i1"), "5", "k1")
    lose(world.entries, at("i1"), "2")
    world.recorded.clear()

    repetido = receive(world.entries, at("i1"), "5", "k1")
    de_outro_tipo = lose(world.entries, at("i1"), "9", "k1")

    assert repetido == de_outro_tipo == primeiro
    assert (primeiro.number, primeiro.request_key) == (1, "k1")
    livro = world.entries.list_entries(at("i1"), before=None, limit=10)
    assert [(e.number, e.request_key) for e in livro] == [(2, None), (1, "k1")]
    assert world.recorded == []


def test_l_se8_a_chave_e_do_livro_e_sem_chave_cada_envio_lanca(world: World) -> None:
    receive(world.entries, at("i1"), "5", "k1")

    assert receive(world.entries, at("i1"), "5", "k2").number == 2  # noqa: PLR2004
    assert receive(world.entries, at("i2"), "5", "k1").number == 1
    assert receive(world.entries, at("i1", U2), "5", "k1").number == 1
    assert receive(world.entries, at("x1", tenant=T2), "5", "k1").number == 1
    assert [receive(world.entries, at("i1"), "5").number for _ in range(2)] == [3, 4]
