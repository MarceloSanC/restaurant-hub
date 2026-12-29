"""A regra da senha nova (ADR 0.0.0038)."""

import pytest

from restaurant_hub.features.identity.domain.exceptions.errors import InvalidPasswordError
from restaurant_hub.features.identity.domain.value_objects.new_password import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    NewPassword,
)

pytestmark = pytest.mark.unit


def test_os_limites_sao_os_da_tela() -> None:
    assert (MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH) == (12, 128)


@pytest.mark.parametrize(
    "senha",
    [
        "a" * 12,
        "a" * 128,
        "123456789012",
        "uma frase qualquer",
        "  com espaços  ",
        "\U0001f355" * 12,
    ],
)
def test_so_o_comprimento_conta_e_a_senha_fica_como_veio(senha: str) -> None:
    assert NewPassword(senha).value == senha


@pytest.mark.parametrize(
    ("senha", "motivo"),
    [
        ("", "pelo menos 12"),
        ("a" * 11, "pelo menos 12"),
        ("\U0001f355" * 11, "pelo menos 12"),
        ("a" * 129, "no máximo 128"),
        ("uma senha com \x00", "caractere inválido"),
        ("uma senha com \ud800", "caractere inválido"),
    ],
)
def test_a_recusa_diz_o_motivo_sem_repetir_a_senha(senha: str, motivo: str) -> None:
    with pytest.raises(InvalidPasswordError, match=motivo) as recusa:
        NewPassword(senha)

    assert not senha or senha not in str(recusa.value)


def test_a_senha_nao_aparece_no_repr() -> None:
    assert "segredo" not in repr(NewPassword("segredo bem comprido"))
