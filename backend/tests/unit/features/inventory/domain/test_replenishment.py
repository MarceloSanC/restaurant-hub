"""O ponto de reposição e o que uma gravação faz com o saldo (Stage 9.7)."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp, StockEntry
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.services.balance_change import (
    BalanceChange,
    balance_changes,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

pytestmark = pytest.mark.unit

_TOMATE = StockAddress(TenantId("t1"), UnitId("u1"), IngredientId("i1"))
_ALHO = StockAddress(TenantId("t1"), UnitId("u1"), IngredientId("i2"))
_STAMP = EntryStamp("ana", datetime(2026, 12, 28, tzinfo=UTC))


def _kg(text: str) -> Quantity:
    return Quantity(Decimal(text), Measure.KILOGRAM)


@pytest.mark.parametrize(
    ("saldo", "atingido", "falta"),
    [("5.001", False, "0"), ("5", True, "0"), ("4.999", True, "0.001"), ("-1", True, "6")],
)
def test_atingido_e_no_ponto_ou_abaixo_dele(saldo: str, atingido: bool, falta: str) -> None:
    ponto = ReorderPoint(_TOMATE, _kg("5"))

    assert ponto.reached(Decimal(saldo)) is atingido
    assert ponto.shortfall(Decimal(saldo)) == Decimal(falta)


@pytest.mark.parametrize(
    ("antes", "depois", "cruzou"),
    [
        ("5.001", "5", True),
        ("9", "-3", True),
        ("9", "5.001", False),
        ("5", "4", False),  # já estava no ponto
        ("4", "5", False),  # repôs, e ainda está no ponto
        ("4", "9", False),
    ],
)
def test_cruzar_e_sair_de_acima_do_ponto(antes: str, depois: str, cruzou: bool) -> None:
    assert ReorderPoint(_TOMATE, _kg("5")).crossed(Decimal(antes), Decimal(depois)) is cruzou


def test_ponto_zero_e_avisar_quando_acabar() -> None:
    ponto = ReorderPoint(_TOMATE, _kg("0"))

    assert ponto.crossed(Decimal("0.001"), Decimal(0))
    assert not ponto.reached(Decimal("0.001"))


def test_varios_lancamentos_do_mesmo_livro_contam_pelo_saldo_de_antes_e_o_de_depois() -> None:
    """Refazer um dia estorna e lança de novo: o saldo do meio não é cruzamento nem reposição."""
    baixa = StockPosition(_TOMATE, 1, Decimal(10)).lose(_kg("6"), _STAMP)
    estorno = StockPosition.after(baixa).reverse(EntryHistory(baixa, False, False), _STAMP)
    nova = StockPosition.after(estorno).lose(_kg("7"), _STAMP)
    alho = StockPosition(_ALHO).receive(_kg("2"), _STAMP)

    assert balance_changes((estorno, alho, nova)) == (
        BalanceChange(_TOMATE, Decimal(4), Decimal(3)),
        BalanceChange(_ALHO, Decimal(0), Decimal(2)),
    )


def test_o_tipo_do_lancamento_nao_importa() -> None:
    posicao = StockPosition(_TOMATE, 1, Decimal(10))
    recebido = posicao.receive(_kg("1"), _STAMP)
    lancamentos: list[StockEntry] = [
        recebido,
        posicao.lose(_kg("1"), _STAMP),
        posicao.count(_kg("3"), _STAMP),
        StockPosition.after(recebido).reverse(EntryHistory(recebido, False, False), _STAMP),
    ]

    assert [(c.before, c.after) for e in lancamentos for c in balance_changes([e])] == [
        (Decimal(10), Decimal(11)),
        (Decimal(10), Decimal(9)),
        (Decimal(10), Decimal(3)),
        (Decimal(11), Decimal(10)),
    ]
