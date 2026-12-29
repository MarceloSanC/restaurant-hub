"""O lançamento de venda no livro: tira, aponta o dia, e não se estorna avulso."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryAlreadyReversedError,
    EntryBelongsToSalesDayError,
    EntryNotReversibleError,
    EntryPrecedesCountError,
    InvalidQuantityError,
    InvalidStockEntryError,
)
from restaurant_hub.features.inventory.domain.value_objects.sales_day_origin import SalesDayOrigin
from tests.unit.features.inventory.domain.test_stock_ledger import STAMP, at, kg

pytestmark = pytest.mark.unit

ORIGIN = SalesDayOrigin(date(2026, 12, 27), 1)


def test_a_venda_tira_do_saldo_e_pode_deixa_lo_negativo() -> None:
    sale = at("1").sell(kg("2.5"), STAMP, ORIGIN)

    assert (sale.number, sale.kind, sale.sales) == (5, EntryKind.SALE, ORIGIN)
    assert (sale.delta, sale.balance_after) == (Decimal("-2.5"), Decimal("-1.5"))
    with pytest.raises(InvalidQuantityError):
        at("1").sell(kg("0"), STAMP, ORIGIN)


def test_so_refazer_o_dia_estorna_a_venda() -> None:
    sale = at("10").sell(kg("2"), STAMP, ORIGIN)
    history = EntryHistory(sale, reversed=False, counted_after=False)
    after = StockPosition.after(sale)

    with pytest.raises(EntryBelongsToSalesDayError):
        after.reverse(history, STAMP)
    undone = after.reverse_sale(history, STAMP)
    assert (undone.kind, undone.reverses, undone.balance_after) == (
        EntryKind.REVERSAL,
        5,
        Decimal(10),
    )
    assert undone.sales is None

    with pytest.raises(EntryAlreadyReversedError):
        after.reverse_sale(replace(history, reversed=True), STAMP)
    with pytest.raises(EntryPrecedesCountError):
        after.reverse_sale(replace(history, counted_after=True), STAMP)
    loss = at("10").lose(kg("2"), STAMP)
    with pytest.raises(EntryNotReversibleError):
        after.reverse_sale(replace(history, entry=loss), STAMP)


def test_so_a_venda_e_toda_ela_aponta_um_dia() -> None:
    sale = at("10").sell(kg("2"), STAMP, ORIGIN)

    for incoherent in (
        {"sales": None},
        {"kind": EntryKind.LOSS},
        {"delta": Decimal(2), "balance_after": Decimal(12)},
    ):
        with pytest.raises(InvalidStockEntryError):
            replace(sale, **incoherent)
    with pytest.raises(InvalidStockEntryError):
        SalesDayOrigin(date(2026, 12, 27), 0)
