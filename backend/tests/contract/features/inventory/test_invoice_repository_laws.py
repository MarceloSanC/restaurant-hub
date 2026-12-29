"""As leis L-NF1 a L-NF6 do `InvoiceRepository`, contra o fake e o Postgres.

As metades concorrentes de L-NF1 e L-NF3 só o banco prova: `test_invoice_concurrency.py`.
"""

from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    InvoiceAlreadyReceivedError,
    InvoiceNotFoundError,
)
from restaurant_hub.features.inventory.domain.entities.received_invoice import ReceivedInvoice
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvoiceAlreadyReversedError,
    InvoicePrecedesCountError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import (
    InvoiceId,
    InvoiceOrigin,
)
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.invoice_support import (
    REVERSAL,
    enter,
    freight,
    invoice,
    undo,
)
from tests.contract.features.inventory.support import (
    STAMP,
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

type Positions = Mapping[IngredientId, StockPosition]


class _Recusa(Exception):
    pass


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def _campos(nota: ReceivedInvoice | None) -> tuple[object, ...]:
    """A igualdade da entidade é só do id; aqui interessa o que foi gravado."""
    assert nota is not None
    return (
        nota.id,
        nota.tenant_id,
        nota.unit_id,
        nota.access_key,
        nota.supplier,
        nota.issued_at,
        nota.received,
        nota.reversal and (nota.reversal.recorded_by, nota.reversal.recorded_at),
    )


def test_l_nf1_a_mesma_nota_nao_entra_duas_vezes_no_restaurante(world: World) -> None:
    enter(world.invoices, invoice("n1"), ("i1", "40"))

    for outra in (invoice("n2"), invoice("n3", unit=U2)):
        with pytest.raises(InvoiceAlreadyReceivedError):
            enter(world.invoices, outra, ("i1", "40"))
    enter(world.invoices, invoice("n4", 2), ("i1", "1"))
    enter(world.invoices, invoice("n5", tenant=T2), ("x1", "7"))

    assert dict(world.entries.list_balances(T1, U1)) == {"i1": Decimal(41)}
    assert dict(world.entries.list_balances(T1, U2)) == {}
    achadas = [
        world.invoices.find_active(tenant, invoice("n", numero).access_key)
        for tenant, numero in ((T1, 1), (T1, 2), (T2, 1), (T2, 2))
    ]
    assert [a and a.id for a in achadas] == ["n1", "n4", "n5", None]


def test_l_nf1_estornada_a_nota_pode_entrar_na_unidade_certa(world: World) -> None:
    enter(world.invoices, invoice("n1"), ("i1", "40"))
    undo(world.invoices, invoice("n1"))
    assert world.invoices.find_active(T1, invoice("n1").access_key) is None

    enter(world.invoices, invoice("n2", unit=U2), ("i1", "40"))

    assert _campos(world.invoices.find_active(T1, invoice("n1").access_key)) == _campos(
        invoice("n2", unit=U2)
    )
    assert world.entries.list_balances(T1, U1)[IngredientId("i1")] == 0
    assert world.entries.list_balances(T1, U2)[IngredientId("i1")] == Decimal(40)


def test_l_nf2_a_nota_e_os_lancamentos_entram_juntos(world: World) -> None:
    enter(world.invoices, invoice("n1"), ("i1", "40"), ("i2", "5"), ("i1", "0.125"))

    livro = world.entries.list_entries(at("i1"), before=None, limit=10)
    assert [(e.number, e.kind, e.balance_after, e.invoice) for e in livro] == [
        (2, EntryKind.INVOICE, Decimal("40.125"), InvoiceOrigin(InvoiceId("n1"), 3)),
        (1, EntryKind.INVOICE, Decimal(40), InvoiceOrigin(InvoiceId("n1"), 1)),
    ]
    (nota,) = world.invoices.list_by_unit(T1, U1, before=None, limit=10)
    assert _campos(nota) == _campos(invoice("n1"))


def test_l_nf2_se_a_decisao_levanta_nada_e_gravado(world: World) -> None:
    def recusa(positions: Positions) -> tuple[StockEntry, ...]:
        raise _Recusa

    with pytest.raises(_Recusa):
        world.invoices.receive(invoice("n1"), frozenset({IngredientId("i1")}), recusa)

    assert world.invoices.list_by_unit(T1, U1, before=None, limit=10) == ()
    enter(world.invoices, invoice("n1"), ("i1", "40"))  # a chave não ficou presa


def test_l_nf2_insumo_que_nao_existe_recusa_a_nota_inteira(world: World) -> None:
    for alheio in ("nada", "x1"):
        with pytest.raises(IngredientNotFoundError):
            enter(world.invoices, invoice("n1"), ("i1", "40"), (alheio, "1"))

    assert dict(world.entries.list_balances(T1, U1)) == {}
    assert world.invoices.find_active(T1, invoice("n1").access_key) is None


def test_l_nf3_a_decisao_parte_do_saldo_atual_de_cada_insumo(world: World) -> None:
    vistas: list[Positions] = []
    nota = invoice("n1")

    def espia(positions: Positions) -> tuple[StockEntry, ...]:
        vistas.append(positions)
        vazio = positions[IngredientId("i2")]
        return (vazio.receive_invoice_item(kg("1"), STAMP, InvoiceOrigin(nota.id, 1)),)

    receive(world.entries, at("i1"), "3")
    world.invoices.receive(nota, frozenset({IngredientId("i1"), IngredientId("i2")}), espia)

    assert {i: (p.address, p.last_number, p.balance) for i, p in vistas[0].items()} == {
        "i1": (at("i1"), 1, Decimal(3)),
        "i2": (at("i2"), 0, Decimal(0)),
    }


def test_l_nf4_o_estorno_recebe_a_nota_e_a_historia_de_cada_lancamento(world: World) -> None:
    receive(world.entries, at("i1"), "3")
    enter(world.invoices, invoice("n1"), ("i1", "40"), ("i2", "5"))
    enter(world.invoices, invoice("n2", 2), ("i1", "9"))  # de outra nota: não aparece
    count(world.entries, at("i2"), "4")
    vistas: list[tuple[ReceivedInvoice, tuple[EntryHistory, ...], Positions]] = []

    def espia(
        nota: ReceivedInvoice, historias: tuple[EntryHistory, ...], posicoes: Positions
    ) -> tuple[ReceivedInvoice, tuple[StockEntry, ...]]:
        vistas.append((nota, historias, posicoes))
        return nota.reverse(historias, posicoes, REVERSAL)

    with pytest.raises(InvoicePrecedesCountError):
        world.invoices.reverse(T1, U1, InvoiceId("n1"), espia)

    ((nota, historias, posicoes),) = vistas
    assert _campos(nota) == _campos(invoice("n1"))
    assert [
        (h.entry.address, h.entry.number, h.entry.invoice, h.reversed, h.counted_after)
        for h in historias
    ] == [
        (at("i1"), 2, InvoiceOrigin(InvoiceId("n1"), 1), False, False),
        (at("i2"), 1, InvoiceOrigin(InvoiceId("n1"), 2), False, True),
    ]
    assert {i: (p.last_number, p.balance) for i, p in posicoes.items()} == {
        "i1": (3, Decimal(52)),
        "i2": (2, Decimal(4)),
    }
    # Recusado: nada mudou, nem no livro, nem na nota.
    assert dict(world.entries.list_balances(T1, U1)) == {"i1": Decimal(52), "i2": Decimal(4)}
    assert world.invoices.find_active(T1, invoice("n1").access_key) is not None


def test_l_nf4_a_nota_estornada_fica_marcada_e_o_livro_volta(world: World) -> None:
    enter(world.invoices, invoice("n1"), ("i1", "40"), ("i2", "5"), ("i1", "1"))

    devolvida = undo(world.invoices, invoice("n1"))

    (gravada,) = world.invoices.list_by_unit(T1, U1, before=None, limit=10)
    esperada = _campos(replace(invoice("n1"), reversal=REVERSAL))
    assert _campos(devolvida) == _campos(gravada) == esperada
    livro = world.entries.list_entries(at("i1"), before=None, limit=2)
    assert [(e.number, e.kind, e.reverses, e.stamp) for e in livro] == [
        (4, EntryKind.REVERSAL, 2, REVERSAL),
        (3, EntryKind.REVERSAL, 1, REVERSAL),
    ]
    assert dict(world.entries.list_balances(T1, U1)) == {"i1": Decimal(0), "i2": Decimal(0)}
    with pytest.raises(InvoiceAlreadyReversedError):
        undo(world.invoices, invoice("n1"))


def test_l_nf4_a_nota_e_da_unidade(world: World) -> None:
    enter(world.invoices, invoice("n1"), ("i1", "40"))

    for alheia in (invoice("nada"), invoice("n1", unit=U2), invoice("n1", tenant=T2)):
        with pytest.raises(InvoiceNotFoundError):
            undo(world.invoices, alheia)


def test_l_nf5_a_lista_vem_da_mais_recente_em_paginas_e_em_ordem_total(world: World) -> None:
    # "B" e "a" no mesmo instante: por codepoint, "a" vem depois de "B", e a lista é decrescente.
    for posicao, (id_, minutos) in enumerate((("c", 0), ("B", 1), ("a", 1), ("b", 2)), start=1):
        nota = invoice(id_, posicao)
        recebida = replace(
            nota.received, recorded_at=nota.received.recorded_at + timedelta(minutes=minutos)
        )
        enter(world.invoices, replace(nota, received=recebida), ("i1", "1"))
    enter(world.invoices, invoice("z", 9, unit=U2), ("i1", "1"))
    enter(world.invoices, invoice("y", 9, tenant=T2), ("x1", "1"))

    def pagina(before: str | None, limit: int) -> list[str]:
        cursor = None if before is None else InvoiceId(before)
        return [n.id for n in world.invoices.list_by_unit(T1, U1, before=cursor, limit=limit)]

    assert pagina(None, 10) == ["b", "a", "B", "c"]
    assert pagina(None, 2) == ["b", "a"]
    assert pagina("a", 2) == ["B", "c"]
    assert pagina("c", 2) == []
    for alheia in ("nada", "z", "y"):
        with pytest.raises(InvoiceNotFoundError):
            pagina(alheia, 2)


def test_l_nf6_os_itens_que_nao_sao_estoque_voltam_com_a_nota_em_toda_leitura(
    world: World,
) -> None:
    itens = (freight(2, "0.5", "10.90"), freight(3), freight(10, "99999999999.9999"))
    com = replace(invoice("n1"), not_stock_items=itens)
    enter(world.invoices, com, ("i1", "40"))
    enter(world.invoices, invoice("n2", 2), ("i1", "1"))
    outra = replace(invoice("n3", 3), not_stock_items=(freight(2),))
    enter(world.invoices, outra, ("i1", "1"))

    achada = world.invoices.find_active(T1, com.access_key)
    listadas = {
        n.id: n.not_stock_items for n in world.invoices.list_by_unit(T1, U1, before=None, limit=10)
    }
    estornada = undo(world.invoices, com)

    assert achada is not None
    assert achada.not_stock_items == estornada.not_stock_items == itens
    assert listadas == {"n1": itens, "n2": (), "n3": (freight(2),)}
    # As casas voltam como a nota as escreveu: `0.5`, e não `0.5000`.
    assert [(str(i.quantity), str(i.total)) for i in listadas[com.id]] == [
        ("0.5", "10.90"),
        ("1.0000", "35.00"),
        ("99999999999.9999", "35.00"),
    ]


def test_l_nf6_a_nota_so_com_eles_entra_e_sai_sem_lancar_nem_avisar(world: World) -> None:
    com = replace(invoice("n1"), not_stock_items=(freight(1),))
    enter(world.invoices, com)
    undo(world.invoices, com)
    enter(world.invoices, replace(com, id=InvoiceId("n2")))

    assert dict(world.entries.list_balances(T1, U1)) == {}
    assert world.recorded == []
    assert [n.id for n in world.invoices.list_by_unit(T1, U1, before=None, limit=10)] == [
        "n2",
        "n1",
    ]
