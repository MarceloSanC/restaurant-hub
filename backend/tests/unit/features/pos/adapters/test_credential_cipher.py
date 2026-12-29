"""A cifra das chaves do PDV: o que abre, o que não abre, e o que nunca aparece."""

import base64
import traceback

import pytest

from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import (
    CredentialCipher,
    SealedCredentials,
)
from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.contract.features.pos.support import T1, T2

pytestmark = pytest.mark.unit

# Fixas: viram id de teste, que o xdist exige igual em todo processo.
_K1, _K2 = (base64.urlsafe_b64encode(byte * 32).decode() for byte in (b"1", b"2"))
_CREDENTIALS = PosCredentials('acesso-"\\{}', "segredo-secreto")


def test_a_primeira_chave_cifra_e_todas_abrem() -> None:
    old = CredentialCipher(f"2026:{_K1}").seal(T1, _CREDENTIALS)
    rotated = CredentialCipher(f" 2027:{_K2} , 2026:{_K1} ")
    new = rotated.seal(T1, _CREDENTIALS)

    assert (old.key_id, new.key_id) == ("2026", "2027")
    assert rotated.open(T1, old) == rotated.open(T1, new) == _CREDENTIALS


def test_o_cifrado_nao_mostra_a_chave_e_nunca_se_repete() -> None:
    cipher = CredentialCipher(f"k:{_K1}")
    first, second = cipher.seal(T1, _CREDENTIALS), cipher.seal(T1, _CREDENTIALS)

    assert first.token != second.token
    for secret in (_CREDENTIALS.access_key, _CREDENTIALS.secret_key):
        assert secret not in first.token
    assert first.token not in repr(first)


@pytest.mark.parametrize("case", ["outro restaurante", "alterado", "chave fora", "id trocado"])
def test_o_que_nao_abre_e_recusado_sem_dizer_o_conteudo(case: str) -> None:
    cipher = CredentialCipher(f"k1:{_K1},k2:{_K2}")
    sealed = cipher.seal(T1, _CREDENTIALS)
    tampered = sealed.token[:40] + ("A" if sealed.token[40] != "A" else "B") + sealed.token[41:]
    tenant, target = {
        "outro restaurante": (T2, sealed),
        "alterado": (T1, SealedCredentials("k1", tampered)),
        "chave fora": (T1, SealedCredentials("k0", sealed.token)),
        "id trocado": (T1, SealedCredentials("k2", sealed.token)),
    }[case]

    with pytest.raises(CredentialUnreadableError) as excinfo:
        cipher.open(tenant, target)

    shown = "".join(traceback.format_exception(excinfo.value))
    assert "segredo" not in shown
    assert "InvalidToken" not in shown


@pytest.mark.parametrize("setting", ["", "  "])
def test_sem_chave_no_servidor_nao_cifra_nem_abre(setting: str) -> None:
    cipher = CredentialCipher(setting)

    with pytest.raises(CredentialEncryptionNotConfiguredError):
        cipher.seal(T1, _CREDENTIALS)
    with pytest.raises(CredentialEncryptionNotConfiguredError):
        cipher.open(T1, SealedCredentials("k1", "x"))


@pytest.mark.parametrize(
    ("setting", "position"),
    [
        (_K1, 1),
        (f":{_K1}", 1),
        (f"a b:{_K1}", 1),
        (f"{'x' * 41}:{_K1}", 1),
        (f"k1:{_K1},", 2),
        (f"k1:{_K1},k1:{_K2}", 2),
        (f"k1:{_K1},k2", 2),
        (f"k1:{_K1},k2:{_K2[:-4]}", 2),
        (f"k1:{_K1},k2:chave-errada-ç", 2),
    ],
)
def test_a_configuracao_malformada_diz_a_posicao_e_nao_o_valor(setting: str, position: int) -> None:
    with pytest.raises(ValueError, match=f"POS_CREDENTIAL_KEYS: .* item {position} ") as excinfo:
        CredentialCipher(setting)

    shown = "".join(traceback.format_exception(excinfo.value, limit=0))
    for value in (_K1, _K2[:-4], "chave-errada"):
        assert value not in shown
