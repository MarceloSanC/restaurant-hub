"""As chaves do PDV: a forma aceita, e o valor que nunca aparece."""

import pytest

from restaurant_hub.features.pos.domain.exceptions.errors import InvalidPosCredentialsError
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import (
    MAX_KEY_LENGTH,
    PosCredentials,
)

pytestmark = pytest.mark.unit


def test_o_repr_nao_mostra_as_chaves() -> None:
    assert repr(PosCredentials("!acesso~", "s" * MAX_KEY_LENGTH)) == "PosCredentials()"


@pytest.mark.parametrize(
    "bad", ["", " ", "segredo x", "segredo\r\nX-Outro: 1", "segredo\x00", "segredoé", "s" * 501]
)
@pytest.mark.parametrize("position", [0, 1])
def test_a_recusa_diz_o_defeito_sem_o_valor(bad: str, position: int) -> None:
    keys = ["boa", "boa"]
    keys[position] = bad

    with pytest.raises(InvalidPosCredentialsError) as excinfo:
        PosCredentials(*keys)
    assert "segredo" not in str(excinfo.value)
    assert ("secreta" in str(excinfo.value)) is (position == 1)
