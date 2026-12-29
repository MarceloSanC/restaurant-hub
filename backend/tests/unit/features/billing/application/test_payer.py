"""Os dados de quem paga: a forma aceita, a normalização e a recusa que não repete o dado."""

import pytest

from restaurant_hub.features.billing.application.errors import InvalidPayerError
from restaurant_hub.features.billing.application.ports.out.payment_provider import Payer
from restaurant_hub.features.billing.application.use_cases._payer import to_payer

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("documento", "normalizado"),
    [
        ("249.715.637-92", "24971563792"),
        ("00.000.000/0001-91", "00000000000191"),
        ("12.abc.345/01de-35", "12ABC34501DE35"),
    ],
)
def test_o_documento_perde_a_pontuacao(documento: str, normalizado: str) -> None:
    assert to_payer(" Zé Ltda ", documento, " a@b.co ") == Payer("Zé Ltda", normalizado, "a@b.co")


@pytest.mark.parametrize(
    ("nome", "documento", "email"),
    [
        ("  ", "24971563792", "a@b.co"),
        ("x" * 201, "24971563792", "a@b.co"),
        ("Zé\nLtda", "24971563792", "a@b.co"),
        ("Zé", "2497156379", "a@b.co"),
        ("Zé", "249715637921", "a@b.co"),
        ("Zé", "٢٤٩٧١٥٦٣٧٩٢", "a@b.co"),
        ("Zé", "00000000000AB1", "a@b.co"),
        ("Zé", "", "a@b.co"),
        ("Zé", "24971563792", "a@b"),
        ("Zé", "24971563792", "a b@c.co"),
        ("Zé", "24971563792", "a@" + "b" * 250 + ".co"),
    ],
)
def test_fora_da_forma_e_recusado_sem_repetir_o_dado(nome: str, documento: str, email: str) -> None:
    with pytest.raises(InvalidPayerError) as erro:
        to_payer(nome, documento, email)
    assert not any(dado.strip() and dado in str(erro.value) for dado in (documento, email))


def test_quem_paga_nao_aparece_no_repr() -> None:
    assert repr(to_payer("Zé", "24971563792", "a@b.co")) == "Payer()"
