"""As regras de cada valor de uma linha de venda."""

from decimal import Decimal

import pytest

from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSaleValueError
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    Money,
    ProductCode,
    ProductName,
    SoldQuantity,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("text", ["=1+1", "+ Bacon", "-", "@x", "001", "Pão à mineira"])
def test_o_texto_e_guardado_como_veio(text: str) -> None:
    """A formula de planilha não é recusada nem alterada aqui (ADR 10.1.0002 §4)."""
    assert ProductCode(text).value == ProductName(text).value == text


@pytest.mark.parametrize(("vo", "limit"), [(ProductCode, 60), (ProductName, 120)])
def test_o_limite_do_texto(vo: type[ProductCode | ProductName], limit: int) -> None:
    assert vo("x" * limit).value == "x" * limit
    with pytest.raises(InvalidSaleValueError, match=str(limit)):
        vo("x" * (limit + 1))


@pytest.mark.parametrize("vo", [ProductCode, ProductName])
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "vazio"),
        ("  ", "vazio"),
        (" 1", "espaço"),
        ("1 ", "espaço"),
        ("a\x00b", "não é texto"),
        ("a\tb", "não é texto"),
        ("a\nb", "não é texto"),
        ("a\ud800b", "não é texto"),
    ],
)
def test_o_texto_recusado(vo: type[ProductCode | ProductName], text: str, reason: str) -> None:
    with pytest.raises(InvalidSaleValueError, match=reason) as excinfo:
        vo(text)
    assert excinfo.value.reason in str(excinfo.value)


@pytest.mark.parametrize(
    ("vo", "raw", "written"),
    [
        (SoldQuantity, "2", "2.000"),
        (SoldQuantity, "0.001", "0.001"),
        (SoldQuantity, "999999.999", "999999.999"),
        (Money, "0", "0.00"),
        (Money, "1.500", "1.50"),
        (Money, "99999999.99", "99999999.99"),
    ],
)
def test_o_numero_sai_na_escala(vo: type[SoldQuantity | Money], raw: str, written: str) -> None:
    assert str(vo(Decimal(raw)).value) == written


@pytest.mark.parametrize(
    ("vo", "raw", "reason"),
    [
        (SoldQuantity, "0", "maior que zero"),
        (SoldQuantity, "-1", "negativo"),
        (SoldQuantity, "0.0001", "3 casas"),
        (SoldQuantity, "1000000", "alto demais"),
        (Money, "-0.01", "negativo"),
        (Money, "0.001", "2 casas"),
        (Money, "100000000", "alto demais"),
        (Money, "NaN", "não é um número"),
        (SoldQuantity, "Infinity", "não é um número"),
        (Money, "1E+999", "alto demais"),
        (Money, "1E-999", "2 casas"),
    ],
)
def test_o_numero_recusado(vo: type[SoldQuantity | Money], raw: str, reason: str) -> None:
    with pytest.raises(InvalidSaleValueError, match=reason):
        vo(Decimal(raw))
