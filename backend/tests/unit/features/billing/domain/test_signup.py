"""O cadastro pendente: o que ele recusa e até quando o link vale."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from restaurant_hub.features.billing.domain.entities.signup import (
    MAX_EMAIL_LENGTH,
    MAX_NAME_LENGTH,
    Signup,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import (
    SIGNUP_WINDOW,
    SignupLimits,
)

pytestmark = pytest.mark.unit

_AGORA = datetime(2027, 1, 10, 12, tzinfo=UTC)
_VENCE = _AGORA + timedelta(hours=72)


def _signup(**campos: Any) -> Signup:  # noqa: ANN401 — o campo trocado pelo caso
    padrao: dict[str, Any] = {
        "tenant_id": TenantId("t1"),
        "restaurant_name": "Cantina",
        "owner_name": "Zé",
        "owner_email": "ze@cantina.com",
        "terms_version": "2027-01",
        "accepted_at": _AGORA,
        "link_fingerprint": "impressao-digital",
        "expires_at": _VENCE,
    }
    return Signup(**{**padrao, **campos})


@pytest.mark.parametrize("campo", ["restaurant_name", "owner_name"])
@pytest.mark.parametrize("valor", ["", "  ", "a\x00b", "x" * (MAX_NAME_LENGTH + 1)])
def test_nome_vazio_longo_ou_com_nul_e_recusado(campo: str, valor: str) -> None:
    with pytest.raises(InvalidSignupError):
        _signup(**{campo: valor})


def test_o_tamanho_maximo_entra() -> None:
    _signup(
        restaurant_name="x" * MAX_NAME_LENGTH,
        owner_name="y" * MAX_NAME_LENGTH,
        owner_email="z" * MAX_EMAIL_LENGTH,
    )


@pytest.mark.parametrize(
    "campos", [{"owner_email": "z" * (MAX_EMAIL_LENGTH + 1)}, {"terms_version": " "}]
)
def test_email_longo_e_termos_sem_versao_sao_recusados(campos: dict[str, str]) -> None:
    with pytest.raises(InvalidSignupError):
        _signup(**campos)


def test_o_link_vale_ate_o_instante_do_vencimento_exclusive() -> None:
    signup = _signup()

    assert signup.is_open(_VENCE - timedelta(microseconds=1))
    assert not signup.is_open(_VENCE)


def test_a_impressao_digital_nao_aparece_no_repr() -> None:
    assert "impressao-digital" not in repr(_signup())


@pytest.mark.parametrize(
    ("por_origem", "por_email", "janela"),
    [(0, 1, SIGNUP_WINDOW), (1, 0, SIGNUP_WINDOW), (1, 1, timedelta(0))],
)
def test_limite_que_nao_deixa_ninguem_entrar_e_recusado(
    por_origem: int, por_email: int, janela: timedelta
) -> None:
    with pytest.raises(InvalidSignupError):
        SignupLimits(por_origem, por_email, janela)
