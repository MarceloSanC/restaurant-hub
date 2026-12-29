"""Os value objects da nota de compra: o que as rotas alcançam sem passar pelo XML."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidInvoiceError
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    AccessKey,
    InvoiceItem,
    PurchaseInvoice,
    Supplier,
    SupplierItem,
)
from tests.fakes.features.inventory.nfe_builder import OTHER_SUPPLIER, SUPPLIER, access_key

pytestmark = pytest.mark.unit

_ITEM = InvoiceItem(1, SupplierItem(SUPPLIER, "TOM-01", "CX"), "TOMATE", Decimal(2), Decimal(180))
_NOTA = PurchaseInvoice(
    AccessKey(access_key(987654321)),
    Supplier(SUPPLIER, "Hortifruti"),
    datetime(2026, 12, 27, tzinfo=UTC),
    (_ITEM,),
)


def test_a_serie_e_o_numero_saem_da_chave() -> None:
    chave = "352612" + SUPPLIER + "55" + "027" + "000001234" + "1" + "00000001" + "7"

    assert (AccessKey(chave).series, AccessKey(chave).number) == (27, 1234)


@pytest.mark.parametrize("chave", ["", access_key()[:-1], access_key() + "1", access_key() + "\n"])
def test_a_chave_tem_44_posicoes(chave: str) -> None:
    with pytest.raises(InvalidInvoiceError):
        AccessKey(chave)


@pytest.mark.parametrize(
    ("documento", "codigo", "unidade"),
    [
        ("", "A", "CX"),
        ("11.222.333/0001-81", "A", "CX"),
        (SUPPLIER.lower() + "a", "A", "CX"),
        (SUPPLIER, "", "CX"),
        (SUPPLIER, "A\x00", "CX"),
        (SUPPLIER, "A" * 61, "CX"),
        (SUPPLIER, "A", " "),
        (SUPPLIER, "A", "CAIXOTE"),
    ],
)
def test_o_item_do_fornecedor_cabe_na_chave_gravada(
    documento: str, codigo: str, unidade: str
) -> None:
    with pytest.raises(InvalidInvoiceError):
        SupplierItem(documento, codigo, unidade)


@pytest.mark.parametrize("quantidade", ["0", "-1", "NaN", "Infinity", "100000000000"])
def test_quantidade_sem_sentido_e_recusada(quantidade: str) -> None:
    with pytest.raises(InvalidInvoiceError):
        replace(_ITEM, quantity=Decimal(quantidade))


def test_a_nota_precisa_de_itens_distintos_do_mesmo_fornecedor_e_de_fuso() -> None:
    alheio = replace(_ITEM, number=2, supplier_item=SupplierItem(OTHER_SUPPLIER, "A", "CX"))
    for mudanca in (
        {"items": ()},
        {"items": (_ITEM, _ITEM)},
        {"items": (_ITEM, alheio)},
        {"issued_at": datetime(2026, 12, 27)},
    ):
        with pytest.raises(InvalidInvoiceError):
            replace(_NOTA, **mudanca)
