"""O valor do link do entregador: aleatório, seguro em URL e fora do banco."""

import re

import pytest

from restaurant_hub.features.delivery.adapters.out.security.courier_link_issuer import (
    Sha256CourierLinkIssuer,
)

pytestmark = pytest.mark.unit

_VALORES = 50


def test_o_valor_tem_256_bits_e_nao_se_repete() -> None:
    emissor = Sha256CourierLinkIssuer()
    valores = {emissor.issue().token for _ in range(_VALORES)}

    assert len(valores) == _VALORES
    # 32 bytes em base64url, sem preenchimento.
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{43}", valor) for valor in valores)


def test_a_impressao_digital_se_refaz_do_valor_e_nao_o_contem() -> None:
    emitido = Sha256CourierLinkIssuer().issue()

    assert emitido.fingerprint == Sha256CourierLinkIssuer().fingerprint(emitido.token)
    assert re.fullmatch(r"[0-9a-f]{64}", emitido.fingerprint)
    assert emitido.token not in repr(emitido)
    assert emitido.fingerprint not in repr(emitido)


def test_um_valor_que_nao_e_unicode_valido_tem_impressao_digital() -> None:
    assert Sha256CourierLinkIssuer().fingerprint("\ud800")
