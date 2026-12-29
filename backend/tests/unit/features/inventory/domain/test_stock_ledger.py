"""O livro de lançamentos: posição, lançamento, contagem e estorno (`stock-ledger.md` §4 a §6)."""

import dataclasses
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.inventory.domain.entities.stock_entry import (
    MAX_NOTE_LENGTH,
    MAX_REQUEST_KEY_LENGTH,
    EntryKind,
    EntryStamp,
    StockEntry,
)
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryAlreadyReversedError,
    EntryNotReversibleError,
    EntryPrecedesCountError,
    InvalidEntryNoteError,
    InvalidIdentifierError,
    InvalidQuantityError,
    InvalidStockEntryError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

pytestmark = pytest.mark.unit

ADDRESS = StockAddress(TenantId("t1"), UnitId("u1"), IngredientId("i1"))
STAMP = EntryStamp("ana", datetime(2026, 12, 28, 9, tzinfo=UTC), "conferido")


def kg(text: str) -> Quantity:
    return Quantity(Decimal(text), Measure.KILOGRAM)


def at(balance: str, number: int = 4) -> StockPosition:
    return StockPosition(ADDRESS, number, Decimal(balance))


def _history(
    entry: StockEntry, *, reversed: bool = False, counted_after: bool = False
) -> EntryHistory:
    return EntryHistory(entry, reversed=reversed, counted_after=counted_after)


def test_o_primeiro_lancamento_parte_do_zero() -> None:
    entry = StockPosition(ADDRESS).receive(kg("12.5"), STAMP)

    assert (entry.number, entry.kind) == (1, EntryKind.RECEIPT)
    assert entry.delta == entry.balance_after == Decimal("12.5")
    assert (entry.address, entry.stamp, entry.reverses) == (ADDRESS, STAMP, None)


def test_entrada_soma_e_perda_tira() -> None:
    entrada = at("10").receive(kg("2.5"), STAMP)
    perda = at("10").lose(kg("2.5"), STAMP)

    assert (entrada.number, entrada.delta, entrada.balance_after) == (
        5,
        Decimal("2.5"),
        Decimal("12.5"),
    )
    assert (perda.kind, perda.delta, perda.balance_after) == (
        EntryKind.LOSS,
        Decimal("-2.5"),
        Decimal("7.5"),
    )


def test_a_perda_maior_que_o_saldo_e_aceita_e_deixa_o_saldo_negativo() -> None:
    assert at("1").lose(kg("3"), STAMP).balance_after == Decimal(-2)


@pytest.mark.parametrize("operation", ["receive", "lose"])
def test_entrada_e_perda_de_zero_sao_recusadas(operation: str) -> None:
    with pytest.raises(InvalidQuantityError, match="maior que zero"):
        getattr(at("1"), operation)(kg("0"), STAMP)


@pytest.mark.parametrize(
    ("saldo", "contado", "diferenca"),
    [("10", "7.5", "-2.5"), ("10", "12", "2"), ("10", "10", "0"), ("-3", "0", "3")],
)
def test_a_contagem_vira_o_saldo_e_guarda_a_diferenca(
    saldo: str, contado: str, diferenca: str
) -> None:
    entry = at(saldo).count(kg(contado), STAMP)

    assert entry.kind is EntryKind.COUNT
    assert entry.balance_after == Decimal(contado)
    assert entry.delta == Decimal(diferenca)


@pytest.mark.parametrize("operation", ["receive", "lose"])
def test_o_estorno_devolve_a_quantidade_inteira(operation: str) -> None:
    errado = getattr(at("10", 4), operation)(kg("3"), STAMP)
    estorno = at("20", 7).reverse(_history(errado), STAMP)

    assert (estorno.number, estorno.kind, estorno.reverses) == (8, EntryKind.REVERSAL, 5)
    assert estorno.delta == -errado.delta
    assert estorno.balance_after == Decimal(20) - errado.delta


def test_contagem_e_estorno_nao_se_estornam() -> None:
    contagem = at("10").count(kg("8"), STAMP)
    estorno = at("10", 7).reverse(_history(at("1").receive(kg("3"), STAMP)), STAMP)

    for entry in (contagem, estorno):
        with pytest.raises(EntryNotReversibleError):
            at("10", 9).reverse(_history(entry), STAMP)


def test_o_mesmo_lancamento_nao_se_estorna_duas_vezes() -> None:
    entrada = at("10").receive(kg("3"), STAMP)

    with pytest.raises(EntryAlreadyReversedError):
        at("10", 7).reverse(_history(entrada, reversed=True), STAMP)


def test_lancamento_anterior_a_uma_contagem_nao_se_estorna() -> None:
    """Entrou 100 em vez de 10, contou-se 10: o estorno levaria o saldo certo a -90."""
    entrada = at("0", 1).receive(kg("100"), STAMP)

    with pytest.raises(EntryPrecedesCountError):
        at("10", 7).reverse(_history(entrada, counted_after=True), STAMP)


_VALIDO: dict[str, Any] = {
    "address": ADDRESS,
    "number": 5,
    "kind": EntryKind.RECEIPT,
    "delta": Decimal(2),
    "balance_after": Decimal(12),
    "stamp": STAMP,
    "reverses": None,
}


@pytest.mark.parametrize(
    "mudancas",
    [
        {"number": 0},
        {"number": 1},
        {"delta": Decimal(0)},
        {"delta": Decimal(-1)},
        {"kind": EntryKind.LOSS},
        {"kind": EntryKind.LOSS, "delta": Decimal(0)},
        {"kind": EntryKind.COUNT, "balance_after": Decimal(-1)},
        {"kind": EntryKind.REVERSAL},
        {"kind": EntryKind.REVERSAL, "reverses": 3, "delta": Decimal(0)},
        {"kind": EntryKind.REVERSAL, "reverses": 5},
        {"kind": EntryKind.REVERSAL, "reverses": 0},
        {"reverses": 3},
    ],
)
def test_lancamento_incoerente_e_irrepresentavel(mudancas: dict[str, Any]) -> None:
    StockEntry(**_VALIDO)
    with pytest.raises(InvalidStockEntryError):
        StockEntry(**{**_VALIDO, **mudancas})


def test_o_autor_e_o_instante_com_fuso_sao_obrigatorios() -> None:
    with pytest.raises(InvalidIdentifierError):
        EntryStamp(" ", STAMP.recorded_at)
    with pytest.raises(InvalidStockEntryError):
        EntryStamp("ana", datetime(2026, 12, 28, 9))


def test_a_observacao_e_opcional_e_tem_limite() -> None:
    quando = STAMP.recorded_at

    assert EntryStamp("ana", quando).note is None
    assert EntryStamp("ana", quando, "x" * MAX_NOTE_LENGTH).note == "x" * MAX_NOTE_LENGTH
    for note in ("", "  ", "a\x00b", "x" * (MAX_NOTE_LENGTH + 1)):
        with pytest.raises(InvalidEntryNoteError):
            EntryStamp("ana", quando, note)


@pytest.mark.parametrize("vazio", ["tenant_id", "unit_id", "ingredient_id"])
def test_endereco_sem_uma_das_partes_e_recusado(vazio: str) -> None:
    partes: dict[str, Any] = {vazio: " "}
    with pytest.raises(InvalidIdentifierError):
        dataclasses.replace(ADDRESS, **partes)


def test_so_a_entrada_e_a_perda_levam_a_chave_do_envio() -> None:
    limite = "k" * MAX_REQUEST_KEY_LENGTH

    assert at("10").receive(kg("1"), STAMP, limite).request_key == limite
    assert at("10").lose(kg("1"), STAMP, "k1").request_key == "k1"
    assert at("10").receive(kg("1"), STAMP).request_key is None
    assert at("10").count(kg("1"), STAMP).request_key is None


@pytest.mark.parametrize("chave", ["", " ", "k\x00", "k" * (MAX_REQUEST_KEY_LENGTH + 1)])
def test_chave_do_envio_invalida(chave: str) -> None:
    with pytest.raises(InvalidStockEntryError, match="chave"):
        at("10").receive(kg("1"), STAMP, chave)
