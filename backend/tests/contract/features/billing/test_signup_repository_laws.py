"""As leis L-SG1 a L-SG4 do `SignupRepository`, contra o fake e contra o Postgres.

L-SG1 sob concorrência é de `test_signup_concurrency.py`, com threads.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from restaurant_hub.features.billing.application.ports.out.signup_repository import (
    SignupRepository,
)
from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import SignupLimits
from tests.contract.features.billing.conftest import Signups

pytestmark = pytest.mark.contract

_AGORA = datetime(2027, 1, 10, 12, tzinfo=UTC)
_HORA = timedelta(hours=1)
_LIMITES = SignupLimits(per_origin=3, per_email=2, window=_HORA)
_QUASE_NADA = timedelta(microseconds=1)


def signup(n: int, email: str = "ze@x.com", *, em: datetime = _AGORA) -> Signup:
    return Signup(
        tenant_id=TenantId(f"t{n}"),
        restaurant_name="Cantina",
        owner_name="Zé",
        owner_email=email,
        terms_version="2027-01",
        accepted_at=em,
        link_fingerprint=f"fp-{n}",
        expires_at=em + timedelta(hours=2),
    )


def _registra(
    repo: SignupRepository,
    n: int,
    email: str = "ze@x.com",
    *,
    origem: str = "a",
    em: datetime = _AGORA,
) -> bool:
    return repo.register(signup(n, email, em=em), origin=origem, limits=_LIMITES)


def test_o_gravado_volta_campo_a_campo_e_o_desconhecido_e_none(signups: Signups) -> None:
    assert _registra(signups.repository, 1)

    assert signups.repository.find_by_fingerprint("fp-1") == signup(1)
    assert signups.repository.find_by_fingerprint("fp-2") is None


def test_l_sg1_e_l_sg2_o_email_no_teto_recusa_de_qualquer_origem(signups: Signups) -> None:
    repo = signups.repository
    assert [_registra(repo, n, origem=f"o{n}") for n in (1, 2, 3)] == [True, True, False]
    assert repo.find_by_fingerprint("fp-3") is None
    # A recusa não contou para a origem dela.
    assert [_registra(repo, n, f"e{n}@x.com", origem="o3") for n in (4, 5, 6)] == [True] * 3


def test_l_sg2_a_origem_no_teto_recusa_qualquer_email(signups: Signups) -> None:
    repo = signups.repository
    assert [_registra(repo, n, f"e{n}@x.com") for n in (1, 2, 3, 4)] == [True, True, True, False]
    assert _registra(repo, 5, "e4@x.com", origem="b")


def test_l_sg2_a_origem_e_o_email_de_mesmo_texto_nao_se_somam(signups: Signups) -> None:
    repo = signups.repository
    assert [_registra(repo, n, origem="ze@x.com") for n in (1, 2)] == [True, True]
    assert _registra(repo, 3, "outro@x.com", origem="ze@x.com")


def test_l_sg3_a_tentativa_deixa_de_contar_quando_a_janela_fecha(signups: Signups) -> None:
    repo = signups.repository
    _registra(repo, 1)
    _registra(repo, 2)

    assert not _registra(repo, 3, em=_AGORA + _HORA - _QUASE_NADA)
    assert _registra(repo, 3, em=_AGORA + _HORA)


def test_l_sg3_o_vencido_some_e_o_confirmado_fica(signups: Signups) -> None:
    repo = signups.repository
    _registra(repo, 1)
    _registra(repo, 2)
    repo.confirm(TenantId("t2"), _AGORA, Subscription(TenantId("t2")))

    _registra(repo, 3, "b@x.com", em=_AGORA + 2 * _HORA - _QUASE_NADA)
    assert repo.find_by_fingerprint("fp-1") is not None
    _registra(repo, 4, "c@x.com", em=_AGORA + 2 * _HORA)

    assert repo.find_by_fingerprint("fp-1") is None
    assert repo.find_by_fingerprint("fp-2") is not None


def test_l_sg3_o_pedido_recusado_tambem_limpa(signups: Signups) -> None:
    repo = signups.repository
    _registra(repo, 1, "velho@x.com")
    depois = _AGORA + 2 * _HORA
    _registra(repo, 2, em=depois - _QUASE_NADA)
    _registra(repo, 3, em=depois - _QUASE_NADA)

    assert not _registra(repo, 4, em=depois)
    assert repo.find_by_fingerprint("fp-1") is None


def test_l_sg4_a_confirmacao_grava_o_instante_e_o_teste(signups: Signups) -> None:
    _registra(signups.repository, 1)
    _registra(signups.repository, 2)
    t1 = TenantId("t1")
    teste = Subscription(t1, trial_ends_on=date(2027, 1, 24))

    assert signups.repository.confirm(t1, _AGORA + _HORA, teste)

    gravado = signups.repository.find_by_fingerprint("fp-1")
    outro = signups.repository.find_by_fingerprint("fp-2")
    assert gravado is not None
    assert outro is not None
    assert (gravado.confirmed_at, outro.confirmed_at) == (_AGORA + _HORA, None)
    assert signups.subscriptions.find_by_tenant(t1) == teste


def test_l_sg4_repetida_vale_o_ultimo_teste_e_o_pago_nao_muda(signups: Signups) -> None:
    _registra(signups.repository, 1)
    t1 = TenantId("t1")
    signups.seed(Subscription(t1, date(2027, 1, 24), date(2027, 2, 24), 25))

    signups.repository.confirm(t1, _AGORA, Subscription(t1, trial_ends_on=date(2027, 1, 25)))

    assert signups.subscriptions.find_by_tenant(t1) == Subscription(
        t1, date(2027, 1, 25), date(2027, 2, 24), 25
    )


def test_l_sg4_cadastro_que_nao_existe_nao_ganha_teste(signups: Signups) -> None:
    t9 = TenantId("t9")

    assert not signups.repository.confirm(t9, _AGORA, Subscription(t9, date(2027, 1, 24)))
    assert signups.subscriptions.find_by_tenant(t9) == Subscription(t9)
