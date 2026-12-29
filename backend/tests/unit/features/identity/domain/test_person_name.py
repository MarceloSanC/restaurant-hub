"""A regra do nome da pessoa (issue #437, ADR 0.0.0039)."""

import pytest

from restaurant_hub.features.billing.domain.entities.signup import MAX_NAME_LENGTH
from restaurant_hub.features.identity.domain.exceptions.errors import InvalidNameError
from restaurant_hub.features.identity.domain.value_objects.person_name import (
    MAX_PERSON_NAME_LENGTH,
    PersonName,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("nome", ["Maria", " Zé  da Silva ", "Ø", "a" * 120])
def test_o_nome_fica_como_foi_escrito(nome: str) -> None:
    assert PersonName(nome).value == nome
    assert PersonName.if_valid(nome) == PersonName(nome)


@pytest.mark.parametrize(
    ("escrito", "motivo"),
    [
        ("", "vazio"),
        (" \t ", "vazio"),
        ("Ana\x00", "caractere inválido"),
        ("Ana\ud800", "caractere inválido"),
        ("a" * 121, "no máximo 120"),
    ],
)
def test_a_recusa_diz_o_motivo_e_o_nome_copiado_vira_nenhum(escrito: str, motivo: str) -> None:
    with pytest.raises(InvalidNameError, match=motivo) as recusa:
        PersonName(escrito)

    assert "Ana" not in str(recusa.value)
    assert PersonName.if_valid(escrito) is None


def test_o_nome_nao_aparece_no_repr() -> None:
    assert "Maria" not in repr(PersonName("Maria"))


def test_o_teto_e_o_do_cadastro_publico() -> None:
    """Um teto maior lá faria o dono confirmar o cadastro e a conta nascer sem o nome dele."""
    assert MAX_PERSON_NAME_LENGTH == MAX_NAME_LENGTH
