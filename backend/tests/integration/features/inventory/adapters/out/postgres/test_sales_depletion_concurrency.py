"""A baixa do dia sob concorrência: o aceite da issue #383, com threads no Postgres."""

import contextlib
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.invoice_repository import (
    PostgresInvoiceRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.sales_depletion_repository import (
    PostgresSalesDepletionRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    DayLedgers,
    DepletedDay,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from tests.contract.features.inventory.invoice_support import enter, invoice
from tests.contract.features.inventory.sales_support import DAY, STAMP, consumption, deplete, ids
from tests.contract.features.inventory.support import T1, U1, at, count, ingredient

pytestmark = pytest.mark.integration

_PRAZO = 0.5


@pytest.fixture
def dias(banco_limpo: Engine) -> PostgresSalesDepletionRepository:
    cadastro = PostgresIngredientRepository(banco_limpo)
    for id_ in ("i1", "i2"):
        cadastro.add(ingredient(id_))
    return PostgresSalesDepletionRepository(banco_limpo, lambda _entries: None)


@pytest.fixture
def livro(banco_limpo: Engine) -> PostgresStockEntryRepository:
    return PostgresStockEntryRepository(banco_limpo, lambda _entries: None)


def _juntos(*tarefas: Callable[[], object]) -> None:
    largada = threading.Barrier(len(tarefas))

    def corre(tarefa: Callable[[], object]) -> None:
        largada.wait(timeout=10)
        tarefa()

    with ThreadPoolExecutor(len(tarefas)) as pool:
        for futuro in [pool.submit(corre, tarefa) for tarefa in tarefas]:
            futuro.result(timeout=30)


def _saldos(livro: PostgresStockEntryRepository) -> dict[str, Decimal]:
    return {str(id_): saldo for id_, saldo in livro.list_balances(T1, U1).items()}


@pytest.mark.parametrize("ja_baixado", [False, True])
def test_dois_pedidos_do_mesmo_dia_baixam_uma_vez_so(
    dias: PostgresSalesDepletionRepository, livro: PostgresStockEntryRepository, ja_baixado: bool
) -> None:
    """O primeiro segura a transação aberta; o segundo espera, e parte do que ele deixou."""
    if ja_baixado:
        deplete(dias, ("i1", "9"))
    consumo = consumption(("i1", "2.5"), ("i2", "1"))
    encontro = threading.Barrier(2)
    revisoes: list[int | None] = []

    def decide(depletion: SalesDepletion | None, ledgers: DayLedgers) -> DepletedDay:
        with contextlib.suppress(threading.BrokenBarrierError):
            encontro.wait(timeout=_PRAZO)
        revisoes.append(None if depletion is None else depletion.revision)
        return consumo.deplete(depletion, ledgers, STAMP)

    def baixa() -> None:
        dias.replace_day(DAY, ids("i1", "i2"), decide)

    _juntos(baixa, baixa)

    assert revisoes == ([1, 2] if ja_baixado else [None, 1])
    assert _saldos(livro) == {"i1": Decimal("-2.5"), "i2": Decimal(-1)}
    vendas = [
        e for e in livro.list_entries(at("i2"), before=None, limit=10) if e.kind is EntryKind.SALE
    ]
    assert len(vendas) == 1


def test_dias_e_notas_com_os_mesmos_insumos_nao_travam_um_ao_outro(
    banco_limpo: Engine, dias: PostgresSalesDepletionRepository, livro: PostgresStockEntryRepository
) -> None:
    notas = PostgresInvoiceRepository(banco_limpo, lambda _entries: None)
    vezes = 10

    def baixa(dia: date) -> Callable[[], None]:
        def corre() -> None:
            for vez in range(1, vezes + 1):
                deplete(dias, ("i2", str(vez)), ("i1", "1"), day=replace(DAY, day=dia))

        return corre

    def recebe() -> None:
        for numero in range(1, vezes + 1):
            enter(notas, invoice(f"n{numero}", numero), ("i2", "1"), ("i1", "1"))

    _juntos(baixa(date(2026, 12, 26)), baixa(date(2026, 12, 27)), recebe)

    assert _saldos(livro) == {"i1": Decimal(vezes - 2), "i2": Decimal(vezes - 2 * vezes)}
    for insumo in ("i1", "i2"):
        saldo = Decimal(0)
        for entrada in reversed(livro.list_entries(at(insumo), before=None, limit=200)):
            saldo += entrada.delta
            assert entrada.balance_after == saldo


def test_contagem_durante_a_baixa_fica_antes_ou_depois_dela(
    dias: PostgresSalesDepletionRepository, livro: PostgresStockEntryRepository
) -> None:
    """Entre o estorno e o lançamento novo não entra contagem."""
    deplete(dias, ("i1", "2"))
    decidindo, contou = threading.Event(), threading.Event()

    def decide(depletion: SalesDepletion | None, ledgers: DayLedgers) -> DepletedDay:
        decidindo.set()
        assert not contou.wait(timeout=_PRAZO)
        return consumption(("i1", "3")).deplete(depletion, ledgers, STAMP)

    def conta() -> None:
        assert decidindo.wait(timeout=10)
        count(livro, at("i1"), "4")
        contou.set()

    _juntos(lambda: dias.replace_day(DAY, ids("i1"), decide), conta)

    entradas = livro.list_entries(at("i1"), before=None, limit=10)
    assert [(e.kind.value, e.balance_after) for e in reversed(entradas)] == [
        ("sale", Decimal(-2)),
        ("reversal", Decimal(0)),
        ("sale", Decimal(-3)),
        ("count", Decimal(4)),
    ]
