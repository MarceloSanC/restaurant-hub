"""A lei L-SE7: toda gravação no livro avisa o ouvinte, uma vez, depois do commit.

**A tabela é total sobre `EntryKind`.** Um tipo novo de lançamento reprova aqui até ganhar o seu
cenário, gravado pelo repositório que o cria: é o que impede uma origem nova de estoque de baixar
saldo sem que o aviso de reposição (Stage 9.7) fique sabendo.
"""

from collections.abc import Callable
from typing import Final

import pytest

from restaurant_hub.features.inventory.application.errors import InvoiceAlreadyReceivedError
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import StockPosition
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvoicePrecedesCountError,
)
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.invoice_support import enter, invoice, undo
from tests.contract.features.inventory.sales_support import deplete
from tests.contract.features.inventory.support import (
    at,
    count,
    ingredient,
    lose,
    receive,
    reverse,
)

pytestmark = pytest.mark.contract


def _estorna_avulso(world: World) -> None:
    receive(world.entries, at("i1"), "5")
    world.recorded.clear()
    reverse(world.entries, at("i1"), 1)


# Tipo → como ele entra no livro. A última gravação do cenário é a que se confere.
_CENARIOS: Final[dict[EntryKind, Callable[[World], object]]] = {
    EntryKind.RECEIPT: lambda world: receive(world.entries, at("i1"), "5"),
    EntryKind.LOSS: lambda world: lose(world.entries, at("i1"), "5"),
    EntryKind.COUNT: lambda world: count(world.entries, at("i1"), "5"),
    EntryKind.REVERSAL: _estorna_avulso,
    EntryKind.INVOICE: lambda world: enter(world.invoices, invoice("n1"), ("i1", "5")),
    EntryKind.SALE: lambda world: deplete(world.depletions, ("i1", "5")),
}


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))


def test_todo_tipo_de_lancamento_tem_cenario() -> None:
    assert set(_CENARIOS) == set(EntryKind)


@pytest.mark.parametrize("tipo", sorted(_CENARIOS))
def test_todo_tipo_avisa_uma_vez_com_o_que_ficou_gravado(world: World, tipo: EntryKind) -> None:
    _CENARIOS[tipo](world)

    gravado = world.entries.list_entries(at("i1"), before=None, limit=1)
    assert gravado[0].kind is tipo
    assert world.recorded == [gravado]


def test_a_nota_avisa_uma_vez_na_entrada_e_uma_no_estorno(world: World) -> None:
    nota = invoice("n1")
    enter(world.invoices, nota, ("i1", "5"), ("i2", "3"), ("i1", "2"))
    undo(world.invoices, nota)

    assert [[(e.address.ingredient_id, e.kind.value) for e in lote] for lote in world.recorded] == [
        [("i1", "invoice"), ("i2", "invoice"), ("i1", "invoice")],
        [("i1", "reversal"), ("i2", "reversal"), ("i1", "reversal")],
    ]


def test_o_dia_refeito_avisa_uma_vez_e_o_que_nao_mudou_nao_avisa(world: World) -> None:
    deplete(world.depletions, ("i1", "5"), ("i2", "3"))
    deplete(world.depletions, ("i1", "5"), ("i2", "3"))
    deplete(world.depletions, ("i1", "6"), ("i2", "3"))

    assert [[(e.address.ingredient_id, e.kind.value) for e in lote] for lote in world.recorded] == [
        [("i1", "sale"), ("i2", "sale")],
        [("i1", "reversal"), ("i1", "sale")],
    ]


def test_quem_ouve_ja_ve_o_lancamento_gravado(world: World) -> None:
    """Depois do commit, e não antes: o ouvinte lê o livro por outra conexão."""
    vistos: list[tuple[StockEntry, ...]] = []

    class _Leitor(list[tuple[StockEntry, ...]]):
        def append(self, lote: tuple[StockEntry, ...]) -> None:
            vistos.append(world.entries.list_entries(at("i1"), before=None, limit=1))

    escuta = world.entries
    leitor = _Leitor()
    if hasattr(escuta, "_ledger"):
        escuta._ledger._on_recorded = leitor.append
    else:
        escuta.on_recorded = leitor.append  # type: ignore[attr-defined]

    gravado = receive(world.entries, at("i1"), "5")

    assert vistos == [(gravado,)]


def test_gravacao_recusada_nao_avisa(world: World) -> None:
    class Recusa(Exception):
        pass

    def recusa(position: StockPosition) -> StockEntry:
        raise Recusa

    enter(world.invoices, invoice("n1"), ("i1", "5"))
    count(world.entries, at("i1"), "4")
    world.recorded.clear()

    with pytest.raises(Recusa):
        world.entries.record(at("i1"), recusa)
    with pytest.raises(InvoiceAlreadyReceivedError):
        enter(world.invoices, invoice("n2"), ("i1", "5"))
    with pytest.raises(InvoicePrecedesCountError):
        undo(world.invoices, invoice("n1"))

    assert world.recorded == []
