"""A nota de compra sob concorrência: o aceite da issue #352, com threads no Postgres."""

import contextlib
import threading
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.invoice_repository import (
    PostgresInvoiceRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientInUseError,
    IngredientNotFoundError,
    InvoiceAlreadyReceivedError,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import StockPosition
from restaurant_hub.features.inventory.domain.exceptions.errors import InvoiceAlreadyReversedError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    UnitId,
)
from tests.contract.features.inventory.invoice_support import enter, invoice, lines, undo
from tests.contract.features.inventory.support import (
    T1,
    U1,
    U2,
    at,
    count,
    ingredient,
    lose,
)

pytestmark = pytest.mark.integration

_PRAZO = 0.5


@pytest.fixture
def cadastro(banco_limpo: Engine) -> PostgresIngredientRepository:
    repository = PostgresIngredientRepository(banco_limpo)
    for id_ in ("i1", "i2"):
        repository.add(ingredient(id_))
    return repository


@pytest.fixture
def notas(banco_limpo: Engine, cadastro: PostgresIngredientRepository) -> PostgresInvoiceRepository:
    return PostgresInvoiceRepository(banco_limpo, lambda _entries: None)


@pytest.fixture
def livro(
    banco_limpo: Engine, cadastro: PostgresIngredientRepository
) -> PostgresStockEntryRepository:
    return PostgresStockEntryRepository(banco_limpo, lambda _entries: None)


def _juntos[T](*tarefas: Callable[[], T]) -> list[T]:
    largada = threading.Barrier(len(tarefas))

    def corre(tarefa: Callable[[], T]) -> T:
        largada.wait(timeout=10)
        return tarefa()

    with ThreadPoolExecutor(len(tarefas)) as pool:
        futuros = [pool.submit(corre, tarefa) for tarefa in tarefas]
        return [futuro.result(timeout=30) for futuro in futuros]


def _tenta(recusa: type[Exception], acao: Callable[[], object]) -> Callable[[], bool]:
    def corre() -> bool:
        try:
            acao()
        except recusa:
            return False
        return True

    return corre


def _saldos(livro: PostgresStockEntryRepository, unidade: UnitId = U1) -> dict[str, Decimal]:
    return {str(id_): saldo for id_, saldo in livro.list_balances(T1, unidade).items()}


@pytest.mark.parametrize("outra_unidade", [U1, U2])
def test_dois_envios_da_mesma_nota_so_um_entra(
    notas: PostgresInvoiceRepository, livro: PostgresStockEntryRepository, outra_unidade: UnitId
) -> None:
    """A primeira segura a transação aberta; a segunda espera por ela, e é recusada."""
    encontro = threading.Barrier(2)
    decidiram: list[str] = []

    def recebe(id_: str, unidade: UnitId) -> None:
        nota = invoice(id_, unit=unidade)

        def decide(positions: Mapping[IngredientId, StockPosition]) -> tuple[StockEntry, ...]:
            decidiram.append(id_)
            with contextlib.suppress(threading.BrokenBarrierError):
                encontro.wait(timeout=_PRAZO)
            return nota.enter(lines(("i1", "40")), positions)

        notas.receive(nota, frozenset({IngredientId("i1")}), decide)

    entraram = _juntos(
        _tenta(InvoiceAlreadyReceivedError, lambda: recebe("n1", U1)),
        _tenta(InvoiceAlreadyReceivedError, lambda: recebe("n2", outra_unidade)),
    )

    assert sorted(entraram) == [False, True]
    assert len(decidiram) == 1
    recebidas = [n for u in (U1, U2) for n in notas.list_by_unit(T1, u, before=None, limit=10)]
    assert [n.id for n in recebidas] == decidiram
    assert sum((*_saldos(livro).values(), *_saldos(livro, U2).values())) == Decimal(40)


def test_notas_com_os_insumos_em_ordem_trocada_nao_travam_uma_a_outra(
    notas: PostgresInvoiceRepository, livro: PostgresStockEntryRepository
) -> None:
    def recebe(serie: int, primeiro: str, segundo: str) -> Callable[[], None]:
        def corre() -> None:
            for vez in range(10):
                numero = serie * 100 + vez
                enter(notas, invoice(f"n{numero}", numero), (primeiro, "2"), (segundo, "1"))

        return corre

    def conta() -> None:
        for _ in range(10):
            lose(livro, at("i1"), "1")

    _juntos(recebe(1, "i1", "i2"), recebe(2, "i2", "i1"), conta)

    assert _saldos(livro) == {"i1": Decimal(20), "i2": Decimal(30)}
    for insumo, total in (("i1", 30), ("i2", 20)):
        entradas = list(reversed(livro.list_entries(at(insumo), before=None, limit=200)))
        assert [e.number for e in entradas] == list(range(1, total + 1))
        saldo = Decimal(0)
        for entrada in entradas:
            saldo += entrada.delta
            assert entrada.balance_after == saldo


def test_contagem_durante_a_nota_fica_antes_ou_depois_dela(
    notas: PostgresInvoiceRepository, livro: PostgresStockEntryRepository
) -> None:
    """O livro fica travado enquanto a nota decide: a contagem não entra entre dois itens."""
    decidindo = threading.Event()
    nota = invoice("n1")

    def decide(positions: Mapping[IngredientId, StockPosition]) -> tuple[StockEntry, ...]:
        decidindo.set()
        assert not contou.wait(timeout=_PRAZO)
        return nota.enter(lines(("i1", "2"), ("i1", "3")), positions)

    contou = threading.Event()

    def conta() -> None:
        assert decidindo.wait(timeout=10)
        count(livro, at("i1"), "4")
        contou.set()

    _juntos(lambda: notas.receive(nota, frozenset({IngredientId("i1")}), decide), conta)

    entradas = livro.list_entries(at("i1"), before=None, limit=10)
    assert [(e.number, e.delta, e.balance_after) for e in entradas] == [
        (3, Decimal(-1), Decimal(4)),
        (2, Decimal(3), Decimal(5)),
        (1, Decimal(2), Decimal(2)),
    ]


def test_dois_estornos_da_mesma_nota_so_um_passa(
    notas: PostgresInvoiceRepository, livro: PostgresStockEntryRepository
) -> None:
    enter(notas, invoice("n1"), ("i1", "40"), ("i2", "5"))
    estorna = _tenta(InvoiceAlreadyReversedError, lambda: undo(notas, invoice("n1")))

    assert sorted(_juntos(estorna, estorna)) == [False, True]
    assert _saldos(livro) == {"i1": Decimal(0), "i2": Decimal(0)}
    assert len(livro.list_entries(at("i1"), before=None, limit=10)) == 2  # noqa: PLR2004


def test_apagar_o_insumo_durante_a_nota_nao_deixa_nota_pela_metade(
    cadastro: PostgresIngredientRepository,
    notas: PostgresInvoiceRepository,
    livro: PostgresStockEntryRepository,
) -> None:
    apagou, entrou = _juntos(
        _tenta(IngredientInUseError, lambda: cadastro.delete(T1, IngredientId("i2"))),
        _tenta(
            IngredientNotFoundError,
            lambda: enter(notas, invoice("n1"), ("i1", "40"), ("i2", "5")),
        ),
    )

    assert apagou != entrou
    assert _saldos(livro) == ({"i1": Decimal(40), "i2": Decimal(5)} if entrou else {})
    assert len(notas.list_by_unit(T1, U1, before=None, limit=10)) == int(entrou)


def test_notas_de_insumos_diferentes_nao_fazem_fila(notas: PostgresInvoiceRepository) -> None:
    encontro = threading.Barrier(2)

    def recebe(id_: str, numero: int, insumo: str) -> Callable[[], None]:
        nota = invoice(id_, numero)

        def decide(positions: Mapping[IngredientId, StockPosition]) -> tuple[StockEntry, ...]:
            encontro.wait(timeout=10)
            return nota.enter(lines((insumo, "1")), positions)

        return lambda: notas.receive(nota, frozenset({IngredientId(insumo)}), decide)

    _juntos(recebe("n1", 1, "i1"), recebe("n2", 2, "i2"))

    assert len(notas.list_by_unit(T1, U1, before=None, limit=10)) == 2  # noqa: PLR2004
