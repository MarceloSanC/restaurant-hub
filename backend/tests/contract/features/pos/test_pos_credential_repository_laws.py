"""As leis L-CR1 a L-CR5, contra o fake e o Postgres com a cifra real."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import Engine

from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import CredentialCipher
from restaurant_hub.features.pos.adapters.out.postgres.pos_credential_repository import (
    PostgresPosCredentialRepository,
)
from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.conftest import truncar_tudo
from tests.contract.features.pos.support import NOW, T1, T2
from tests.fakes.features.pos.in_memory_pos_credential_repository import (
    InMemoryPosCredentialRepository,
)

pytestmark = pytest.mark.contract

# O mesmo armazenamento, visto por um servidor com estas chaves (a primeira cifra).
type Open = Callable[..., PosCredentialRepository]

_FIRST = PosCredentials("acesso-1", "segredo-1")
_SECOND = PosCredentials("acesso-2", "segredo-2")


@pytest.fixture(params=("fake", "postgres"))
def server(request: pytest.FixtureRequest) -> Open:
    if request.param == "fake":
        stored = InMemoryPosCredentialRepository().stored
        return lambda *keys: InMemoryPosCredentialRepository(keys, stored)
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    values = {key_id: Fernet.generate_key().decode() for key_id in ("k1", "k2")}
    return lambda *keys: PostgresPosCredentialRepository(
        engine, CredentialCipher(",".join(f"{key_id}:{values[key_id]}" for key_id in keys))
    )


def test_l_cr2_gravar_de_novo_substitui_o_par_e_o_instante(server: Open) -> None:
    repository = server("k1")
    assert repository.find_credentials(T1) is None
    assert repository.find_saved_at(T1) is None

    repository.save(T1, _FIRST, saved_by="ana", saved_at=NOW)
    assert (repository.find_credentials(T1), repository.find_saved_at(T1)) == (_FIRST, NOW)

    later = NOW + timedelta(days=1)
    repository.save(T1, _SECOND, saved_by="bia", saved_at=later)
    assert (repository.find_credentials(T1), repository.find_saved_at(T1)) == (_SECOND, later)


def test_l_cr4_um_restaurante_nao_le_nem_apaga_a_do_outro(server: Open) -> None:
    repository = server("k1")
    repository.save(T1, _FIRST, saved_by="ana", saved_at=NOW)
    assert (repository.find_credentials(T2), repository.find_saved_at(T2)) == (None, None)

    repository.save(T2, _SECOND, saved_by="caio", saved_at=NOW)
    repository.delete(T1)
    repository.delete(T1)

    assert (repository.find_credentials(T1), repository.find_saved_at(T1)) == (None, None)
    assert repository.find_credentials(T2) == _SECOND


def test_l_cr1_l_cr3_sem_chave_no_servidor_nada_e_gravado_nem_aberto(server: Open) -> None:
    without = server()
    with pytest.raises(CredentialEncryptionNotConfiguredError):
        without.save(T1, _FIRST, saved_by="ana", saved_at=NOW)
    assert without.find_saved_at(T1) is None

    server("k1").save(T1, _FIRST, saved_by="ana", saved_at=NOW)
    with pytest.raises(CredentialEncryptionNotConfiguredError):
        without.save(T1, _SECOND, saved_by="ana", saved_at=NOW)
    with pytest.raises(CredentialEncryptionNotConfiguredError):
        without.find_credentials(T1)
    assert without.find_saved_at(T1) == NOW
    assert server("k1").find_credentials(T1) == _FIRST


def test_l_cr5_a_troca_da_chave_do_servidor(server: Open) -> None:
    server("k1").save(T1, _FIRST, saved_by="ana", saved_at=NOW)

    # A nova na frente: a antiga ainda abre o que cifrou, e gravar de novo passa para a nova.
    both = server("k2", "k1")
    assert both.find_credentials(T1) == _FIRST
    with pytest.raises(CredentialUnreadableError):
        server("k2").find_credentials(T1)
    both.save(T1, _FIRST, saved_by="ana", saved_at=NOW)
    assert server("k2").find_credentials(T1) == _FIRST
