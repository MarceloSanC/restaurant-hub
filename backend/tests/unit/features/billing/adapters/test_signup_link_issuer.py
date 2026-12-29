"""O valor do link de confirmação: aleatório, seguro em URL e fora do banco."""

import re

import pytest

from restaurant_hub.features.billing.adapters.out.security.signup_link_issuer import (
    Sha256SignupLinkIssuer,
)

pytestmark = pytest.mark.unit

_VALORES = 50


def test_o_valor_tem_256_bits_e_nao_se_repete() -> None:
    emissor = Sha256SignupLinkIssuer()
    valores = {emissor.issue().value for _ in range(_VALORES)}

    assert len(valores) == _VALORES
    # 32 bytes em base64url, sem preenchimento.
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{43}", valor) for valor in valores)


def test_um_valor_que_nao_e_unicode_valido_tem_impressao_digital() -> None:
    assert Sha256SignupLinkIssuer().fingerprint("\ud800")


def test_a_impressao_digital_se_refaz_do_valor_e_nao_o_contem() -> None:
    emitido = Sha256SignupLinkIssuer().issue()

    assert emitido.fingerprint == Sha256SignupLinkIssuer().fingerprint(emitido.value)
    assert re.fullmatch(r"[0-9a-f]{64}", emitido.fingerprint)
    assert emitido.value not in repr(emitido)
    assert emitido.fingerprint not in repr(emitido)
