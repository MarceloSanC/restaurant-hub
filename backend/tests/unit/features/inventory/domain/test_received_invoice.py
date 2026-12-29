"""A nota no livro: entra inteira, sai inteira, e o lançamento dela não se estorna avulso."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.entities.received_invoice import (
    InvoiceLine,
    ReceivedInvoice,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import (
    EntryKind,
    EntryStamp,
    StockEntry,
)
from restaurant_hub.features.inventory.domain.entities.stock_position import (
    EntryHistory,
    StockPosition,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
    SupplierItemLink,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryBelongsToInvoiceError,
    EntryNotReversibleError,
    InvalidIdentifierError,
    InvalidInvoiceError,
    InvalidStockEntryError,
    InvoiceAlreadyReversedError,
    InvoicePrecedesCountError,
)
from restaurant_hub.features.inventory.domain.value_objects.conversion_factor import (
    ConversionFactor,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    Supplier,
    SupplierItem,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import (
    InvoiceId,
    InvoiceOrigin,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.nfe_builder import SUPPLIER, access_key

pytestmark = pytest.mark.unit

T1, U1 = TenantId("t1"), UnitId("u1")
I1, I2 = IngredientId("i1"), IngredientId("i2")
ANA = EntryStamp("ana", datetime(2026, 12, 28, 9, tzinfo=UTC))
BIA = EntryStamp("bia", datetime(2026, 12, 28, 10, tzinfo=UTC), "nota errada")
NOTA = ReceivedInvoice(
    id=InvoiceId("n1"),
    tenant_id=T1,
    unit_id=U1,
    access_key=AccessKey(access_key()),
    supplier=Supplier(SUPPLIER, "Hortifruti"),
    issued_at=datetime(2026, 12, 27, tzinfo=UTC),
    received=ANA,
)


def _kg(text: str) -> Quantity:
    return Quantity(Decimal(text), Measure.KILOGRAM)


def _at(ingredient: IngredientId, number: int = 0, balance: str = "0") -> StockPosition:
    return StockPosition(StockAddress(T1, U1, ingredient), number, Decimal(balance))


LINHAS = (InvoiceLine(1, I1, _kg("40")), InvoiceLine(2, I2, _kg("5")), InvoiceLine(3, I1, _kg("1")))
POSICOES = {I1: _at(I1, 7, "-2"), I2: _at(I2)}


def _historias(entries: tuple[StockEntry, ...], *contados: int) -> tuple[EntryHistory, ...]:
    return tuple(
        EntryHistory(e, reversed=False, counted_after=i in contados)
        for i, e in enumerate(entries, start=1)
    )


def test_um_lancamento_por_item_e_itens_do_mesmo_insumo_em_sequencia() -> None:
    entries = NOTA.enter(LINHAS, POSICOES)

    assert [
        (e.address.ingredient_id, e.number, e.kind, e.delta, e.balance_after, e.invoice)
        for e in entries
    ] == [
        (I1, 8, EntryKind.INVOICE, Decimal(40), Decimal(38), InvoiceOrigin(NOTA.id, 1)),
        (I2, 1, EntryKind.INVOICE, Decimal(5), Decimal(5), InvoiceOrigin(NOTA.id, 2)),
        (I1, 9, EntryKind.INVOICE, Decimal(1), Decimal(39), InvoiceOrigin(NOTA.id, 3)),
    ]
    assert {e.stamp for e in entries} == {ANA}


def test_o_estorno_desfaz_cada_lancamento_e_marca_a_nota() -> None:
    entries = NOTA.enter(LINHAS, POSICOES)

    # Entre a entrada e o estorno, perderam-se 4 kg de i1.
    estornada, desfeitos = NOTA.reverse(
        _historias(entries), {I1: _at(I1, 10, "35"), I2: _at(I2, 1, "5")}, BIA
    )

    assert [
        (e.address.ingredient_id, e.number, e.kind, e.delta, e.balance_after, e.reverses)
        for e in desfeitos
    ] == [
        (I1, 11, EntryKind.REVERSAL, Decimal(-40), Decimal(-5), 8),
        (I2, 2, EntryKind.REVERSAL, Decimal(-5), Decimal(0), 1),
        (I1, 12, EntryKind.REVERSAL, Decimal(-1), Decimal(-6), 9),
    ]
    assert {e.stamp for e in desfeitos} == {BIA}
    assert (NOTA.reversal, estornada.reversal, estornada.received) == (None, BIA, ANA)
    with pytest.raises(InvoiceAlreadyReversedError):
        estornada.reverse(_historias(entries), POSICOES, BIA)


def test_uma_contagem_de_um_insumo_impede_o_estorno_da_nota_inteira() -> None:
    entries = NOTA.enter(LINHAS, POSICOES)

    with pytest.raises(InvoicePrecedesCountError, match=r"itens 1, 3\)"):
        NOTA.reverse(_historias(entries, 1, 3), POSICOES, BIA)


def test_o_lancamento_de_nota_nao_se_estorna_sozinho_nem_o_manual_pela_nota() -> None:
    posicao = _at(I1)
    de_nota = posicao.receive_invoice_item(_kg("1"), ANA, InvoiceOrigin(NOTA.id, 1))
    manual = posicao.receive(_kg("1"), ANA)

    with pytest.raises(EntryBelongsToInvoiceError):
        posicao.reverse(EntryHistory(de_nota, reversed=False, counted_after=False), BIA)
    with pytest.raises(EntryNotReversibleError):
        posicao.reverse_invoice_item(EntryHistory(manual, False, False), BIA)


def test_so_o_lancamento_de_nota_aponta_uma_nota_e_ele_sempre_soma() -> None:
    de_nota = _at(I1).receive_invoice_item(_kg("1"), ANA, InvoiceOrigin(NOTA.id, 1))

    for mudanca in (
        {"invoice": None},
        {"kind": EntryKind.RECEIPT},
        {"delta": Decimal(-1), "balance_after": Decimal(-1)},
    ):
        with pytest.raises(InvalidStockEntryError):
            replace(de_nota, **mudanca)


def test_identificador_vazio_e_recusado_e_a_igualdade_e_por_identidade() -> None:
    for campo in ("id", "tenant_id", "unit_id"):
        with pytest.raises(InvalidIdentifierError):
            replace(NOTA, **{campo: " "})  # type: ignore[arg-type]
    with pytest.raises(InvalidIdentifierError):
        InvoiceOrigin(InvoiceId(""), 1)
    ligacao = SupplierItemLink(
        T1, U1, SupplierItem(SUPPLIER, "A", "CX"), I1, ConversionFactor(Decimal(1))
    )
    for campo in ("tenant_id", "unit_id", "ingredient_id"):
        with pytest.raises(InvalidIdentifierError):
            replace(ligacao, **{campo: ""})  # type: ignore[arg-type]
    marca = NotStockItem(T1, U1, SupplierItem(SUPPLIER, "A", "CX"))
    for campo in ("tenant_id", "unit_id"):
        with pytest.raises(InvalidIdentifierError):
            replace(marca, **{campo: ""})  # type: ignore[arg-type]

    assert replace(NOTA, reversal=BIA) == NOTA
    assert len({NOTA, replace(NOTA, reversal=BIA), replace(NOTA, id=InvoiceId("n2"))}) == 2  # noqa: PLR2004
    assert NOTA != "n1"


def test_item_que_nao_e_estoque_nao_lanca_nem_por_engano() -> None:
    frete = InvoiceItem(2, SupplierItem(SUPPLIER, "FRETE", "UN"), "FRETE", Decimal(1), Decimal(35))
    nota = replace(NOTA, not_stock_items=(frete,))

    with pytest.raises(InvalidInvoiceError):
        nota.enter(LINHAS, POSICOES)

    assert [e.invoice for e in nota.enter((LINHAS[0], LINHAS[2]), POSICOES)] == [
        InvoiceOrigin(NOTA.id, 1),
        InvoiceOrigin(NOTA.id, 3),
    ]
    assert nota.enter((), {}) == ()
