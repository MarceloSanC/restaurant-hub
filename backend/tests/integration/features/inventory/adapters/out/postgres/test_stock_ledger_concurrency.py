"""Lançamentos concorrentes não se perdem — o aceite da Stage 9.2, com threads no Postgres.

O `decide` de cada thread **espera a outra chegar** antes de devolver o lançamento: sem o lock,
as duas leriam o mesmo saldo. Com o lock a segunda não chega a `decide`, a espera estoura o
prazo e a primeira segue; é a prova de que as decisões não se sobrepõem.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientInUseError,
    IngredientNotFoundError,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import StockPosition
from restaurant_hub.features.inventory.domain.exceptions.errors import EntryAlreadyReversedError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from tests.contract.features.inventory.support import (
    STAMP,
    T1,
    at,
    ingredient,
    kg,
    lose,
    receive,
    reverse,
)

pytestmark = pytest.mark.integration

_PRAZO = 0.5
_LIVRO = at("i1")


@pytest.fixture
def entries(banco_limpo: Engine) -> PostgresStockEntryRepository:
    PostgresIngredientRepository(banco_limpo).add(ingredient("i1"))
    return PostgresStockEntryRepository(banco_limpo, lambda _entries: None)


def _livro(entries: PostgresStockEntryRepository) -> list[StockEntry]:
    return list(reversed(entries.list_entries(_LIVRO, before=None, limit=200)))


def _juntos[T](*tarefas: Callable[[], T]) -> list[T]:
    largada = threading.Barrier(len(tarefas))

    def corre(tarefa: Callable[[], T]) -> T:
        largada.wait(timeout=10)
        return tarefa()

    with ThreadPoolExecutor(len(tarefas)) as pool:
        futuros = [pool.submit(corre, tarefa) for tarefa in tarefas]
        return [futuro.result(timeout=30) for futuro in futuros]


def test_contagem_e_perda_ao_mesmo_tempo_nao_perdem_lancamento(
    entries: PostgresStockEntryRepository,
) -> None:
    receive(entries, _LIVRO, "10")
    encontro = threading.Barrier(2)
    sobrepostas: list[bool] = []

    def espera_a_outra() -> None:
        try:
            encontro.wait(timeout=_PRAZO)
            sobrepostas.append(True)
        except threading.BrokenBarrierError:
            sobrepostas.append(False)

    def conta(position: StockPosition) -> StockEntry:
        espera_a_outra()
        return position.count(kg("8"), STAMP)

    def perde(position: StockPosition) -> StockEntry:
        espera_a_outra()
        return position.lose(kg("3"), STAMP)

    _juntos(lambda: entries.record(_LIVRO, conta), lambda: entries.record(_LIVRO, perde))

    livro = _livro(entries)
    assert sobrepostas == [False, False]
    assert [e.number for e in livro] == [1, 2, 3]
    # As duas ordens são corretas, e cada uma tem um só resultado possível.
    assert [(e.kind, e.delta, e.balance_after) for e in livro[1:]] in (
        [
            (EntryKind.COUNT, Decimal(-2), Decimal(8)),
            (EntryKind.LOSS, Decimal(-3), Decimal(5)),
        ],
        [
            (EntryKind.LOSS, Decimal(-3), Decimal(7)),
            (EntryKind.COUNT, Decimal(1), Decimal(8)),
        ],
    )


def test_muitos_lancamentos_concorrentes_fecham_a_conta(
    entries: PostgresStockEntryRepository,
) -> None:
    def trabalha(recebe: bool) -> Callable[[], None]:
        def corre() -> None:
            for _ in range(10):
                (receive if recebe else lose)(entries, _LIVRO, "0.3" if recebe else "0.1")

        return corre

    _juntos(*(trabalha(indice % 2 == 0) for indice in range(4)))

    livro = _livro(entries)
    assert [e.number for e in livro] == list(range(1, 41))
    saldo = Decimal(0)
    for entry in livro:
        saldo += entry.delta
        assert entry.balance_after == saldo
    assert saldo == Decimal(4)


def test_dois_estornos_do_mesmo_lancamento_so_um_passa(
    entries: PostgresStockEntryRepository,
) -> None:
    receive(entries, _LIVRO, "10")

    def tenta() -> bool:
        try:
            reverse(entries, _LIVRO, 1)
        except EntryAlreadyReversedError:
            return False
        return True

    assert sorted(_juntos(tenta, tenta)) == [False, True]
    assert [e.balance_after for e in _livro(entries)] == [Decimal(10), Decimal(0)]


def test_apagar_o_insumo_e_lancar_ao_mesmo_tempo_nao_deixa_orfao(
    banco_limpo: Engine, entries: PostgresStockEntryRepository
) -> None:
    cadastro = PostgresIngredientRepository(banco_limpo)

    def apaga() -> bool:
        try:
            cadastro.delete(T1, IngredientId("i1"))
        except IngredientInUseError:
            return False
        return True

    def lanca() -> bool:
        try:
            receive(entries, _LIVRO, "1")
        except IngredientNotFoundError:
            return False
        return True

    apagou, lancou = _juntos(apaga, lanca)

    assert apagou != lancou
    assert (cadastro.find_by_id(T1, IngredientId("i1")) is None) == apagou
    assert len(_livro(entries)) == int(lancou)


def test_livros_diferentes_nao_fazem_fila(
    banco_limpo: Engine, entries: PostgresStockEntryRepository
) -> None:
    """O lock é do endereço: a segunda grava enquanto a primeira ainda decide."""
    PostgresIngredientRepository(banco_limpo).add(ingredient("i2"))
    encontro = threading.Barrier(2)

    def decide(position: StockPosition) -> StockEntry:
        encontro.wait(timeout=10)
        return position.receive(kg("1"), STAMP)

    gravados = _juntos(
        lambda: entries.record(_LIVRO, decide), lambda: entries.record(at("i2"), decide)
    )

    assert [e.number for e in gravados] == [1, 1]


def test_o_saldo_e_lido_pelo_indice_da_chave(
    banco_limpo: Engine, entries: PostgresStockEntryRepository
) -> None:
    """ADR 9.2.0001 §1: a leitura do saldo busca a ponta do livro, e não o livro inteiro."""
    with banco_limpo.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO stock_entries SELECT 't1', 'u1', 'i1', n, 'receipt', 1, n, 'ana', "
                "now(), NULL, NULL FROM generate_series(1, 20000) n"
            )
        )
        conexao.execute(text("ANALYZE stock_entries"))
        plano = "\n".join(
            linha[0]
            for linha in conexao.execute(
                text(
                    "EXPLAIN SELECT balance_after FROM stock_entries WHERE tenant_id = 't1' AND "
                    "unit_id = 'u1' AND ingredient_id = 'i1' ORDER BY number DESC LIMIT 1"
                )
            )
        )

    assert "Index Scan Backward using pk_stock_entries" in plano
    assert entries.list_balances(T1, _LIVRO.unit_id) == {"i1": Decimal(20000)}


def test_envios_iguais_ao_mesmo_tempo_gravam_um_lancamento_e_avisam_uma_vez(
    banco_limpo: Engine,
) -> None:
    PostgresIngredientRepository(banco_limpo).add(ingredient("i1"))
    avisos: list[tuple[StockEntry, ...]] = []
    entries = PostgresStockEntryRepository(banco_limpo, avisos.append)

    respostas = _juntos(*(lambda: receive(entries, _LIVRO, "5", "k1") for _ in range(4)))

    (gravado,) = _livro(entries)
    assert respostas == [gravado] * 4
    assert avisos == [(gravado,)]
