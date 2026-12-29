"""Conversão de caixa para insumo: conta exata, um arredondamento, no fim (ADR 9.4.0001 §4)."""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidConversionFactorError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.conversion_factor import (
    MAX_FACTOR,
    ConversionFactor,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("vendido", "fator", "medida", "esperado"),
    [
        ("2.0000", "20", Measure.KILOGRAM, "40.000"),
        ("0.1", "3", Measure.KILOGRAM, "0.300"),  # em ponto flutuante, 0.30000000000000004
        ("1.2345", "1", Measure.KILOGRAM, "1.234"),  # meio exato: vai para o par
        ("1.2355", "1", Measure.KILOGRAM, "1.236"),
        ("1.23451", "1", Measure.KILOGRAM, "1.235"),
        ("3", "0.333333", Measure.KILOGRAM, "1.000"),
        ("2.5", "1", Measure.GRAM, "2"),
        ("3.5", "1", Measure.MILLILITER, "4"),
        ("0.125", "1", Measure.PIECE, "0.12"),
        ("0.0005", "1.5", Measure.LITER, "0.001"),
        ("0.0005", "0.5", Measure.LITER, None),
        ("0.4", "1", Measure.GRAM, None),
    ],
)
def test_o_arredondamento_e_um_so_no_fim_e_o_meio_vai_para_o_par(
    vendido: str, fator: str, medida: Measure, esperado: str | None
) -> None:
    factor = ConversionFactor(Decimal(fator))
    if esperado is None:
        with pytest.raises(InvalidQuantityError, match="some ao converter"):
            factor.convert(Decimal(vendido), medida)
        return

    assert str(factor.convert(Decimal(vendido), medida).amount) == esperado


def test_a_conta_e_exata_com_todos_os_digitos_que_cabem() -> None:
    """15 dígitos da nota por 12 do fator: 27, dentro dos 28 do contexto do `decimal`."""
    vendido, fator = Decimal("12345678901.2345"), Decimal("0.004999")

    convertido = ConversionFactor(fator).convert(vendido, Measure.KILOGRAM)

    inteiro = 123456789012345 * 4999  # a mesma conta em inteiros, com 10 casas
    assert convertido.amount == Decimal(round(inteiro / 10**7)).scaleb(-3)
    assert Decimal("99999999999.9999") * Decimal("999998.999999") == (
        Decimal(999999999999999 * 999998999999).scaleb(-10)
    )


def test_o_que_passa_do_maximo_nao_converte() -> None:
    with pytest.raises(InvalidQuantityError):
        ConversionFactor(MAX_FACTOR).convert(Decimal("99999999999.9999"), Measure.KILOGRAM)


@pytest.mark.parametrize(
    "fator", ["0", "-1", "NaN", "Infinity", "1000000", "0.0000001", "1.1234567"]
)
def test_fator_que_nao_serve_e_recusado_e_nao_arredondado(fator: str) -> None:
    with pytest.raises(InvalidConversionFactorError):
        ConversionFactor(Decimal(fator))


def test_o_mesmo_fator_escrito_de_dois_jeitos_e_igual() -> None:
    assert str(ConversionFactor(Decimal(12)).value) == "12.000000"
    assert ConversionFactor(Decimal(12)) == ConversionFactor(Decimal("12.0"))
