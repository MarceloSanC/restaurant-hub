"""Unidade de medida e quantidade exata (`stock-ledger.md` §3)."""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.measure import (
    MAX_QUANTITY,
    Measure,
    Quantity,
)

pytestmark = pytest.mark.unit


def test_a_escala_de_cada_unidade_de_medida() -> None:
    """Total e exata: medida nova sem escala reprova aqui, e não no primeiro lançamento."""
    assert {m: m.scale for m in Measure} == {
        Measure.KILOGRAM: 3,
        Measure.GRAM: 0,
        Measure.LITER: 3,
        Measure.MILLILITER: 0,
        Measure.PIECE: 2,
    }


@pytest.mark.parametrize("measure", list(Measure))
def test_a_casa_mais_fina_entra_e_a_seguinte_e_recusada(measure: Measure) -> None:
    finest = Decimal(1).scaleb(-measure.scale)

    assert Quantity(finest, measure).amount == finest
    with pytest.raises(InvalidQuantityError, match="casa"):
        Quantity(finest / 10, measure)


def test_a_soma_e_exata_onde_o_ponto_flutuante_erra() -> None:
    soma = sum((Quantity(Decimal("0.1"), Measure.KILOGRAM).amount for _ in range(3)), Decimal(0))

    assert soma == Decimal("0.3")
    assert sum([0.1] * 3) != float("0.3")


@pytest.mark.parametrize(
    ("texto", "measure", "escrita"),
    [
        ("5", Measure.KILOGRAM, "5.000"),
        ("5.000", Measure.GRAM, "5"),
        ("0", Measure.LITER, "0.000"),
        ("-0", Measure.LITER, "0.000"),
        ("1.5", Measure.PIECE, "1.50"),
    ],
)
def test_o_valor_e_escrito_na_escala_da_medida(texto: str, measure: Measure, escrita: str) -> None:
    assert str(Quantity(Decimal(texto), measure).amount) == escrita


@pytest.mark.parametrize("texto", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_o_que_nao_e_numero_e_recusado(texto: str) -> None:
    with pytest.raises(InvalidQuantityError, match="não é um número"):
        Quantity(Decimal(texto), Measure.KILOGRAM)


def test_negativa_e_acima_do_maximo_sao_recusadas_e_o_maximo_entra() -> None:
    assert Quantity(MAX_QUANTITY, Measure.GRAM).amount == MAX_QUANTITY
    with pytest.raises(InvalidQuantityError, match="máximo"):
        Quantity(MAX_QUANTITY + 1, Measure.GRAM)
    with pytest.raises(InvalidQuantityError, match="negativa"):
        Quantity(Decimal(-1), Measure.GRAM)


def test_o_saldo_negativo_se_escreve_na_escala_sem_ser_recusado() -> None:
    assert str(Measure.KILOGRAM.at_scale(Decimal("-2.5"))) == "-2.500"
