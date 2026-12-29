"""O cadastro público sobre os fakes: o que se cria, quando, e o que a recusa não conta."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.dtos.commands import (
    ConfirmSignupCommand,
    RequestSignupCommand,
)
from restaurant_hub.features.billing.application.dtos.results import ConfirmedSignupResult
from restaurant_hub.features.billing.application.errors import (
    InvalidSignupLinkError,
    TermsVersionOutdatedError,
    TooManySignupsError,
)
from restaurant_hub.features.billing.application.use_cases.confirm_signup import (
    ConfirmSignupUseCase,
)
from restaurant_hub.features.billing.application.use_cases.request_signup import (
    RequestSignupUseCase,
)
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.features.billing.domain.value_objects.signup_limits import (
    SIGNUP_WINDOW,
    SignupLimits,
)
from tests.fakes.features.billing.fake_signup_link_issuer import FakeSignupLinkIssuer
from tests.fakes.features.billing.in_memory_owner_accounts import InMemoryOwnerAccounts
from tests.fakes.features.billing.in_memory_signup_repository import InMemorySignupRepository
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import EmailSenderFailure, RecordingEmailSender

pytestmark = pytest.mark.unit

_TERMOS = "2027-01"
_COM_CONTA = "dono@bistro.com"
_BASE = "https://app.test"


@dataclass
class _Mundo:
    """Uma conta existente; 2 pedidos por e-mail e 4 por origem em cada hora."""

    signups: InMemorySignupRepository = field(default_factory=InMemorySignupRepository)
    accounts: InMemoryOwnerAccounts = field(
        default_factory=lambda: InMemoryOwnerAccounts(_COM_CONTA)
    )
    sender: RecordingEmailSender = field(default_factory=RecordingEmailSender)
    # 01:30 UTC do dia 11 é ainda dia 10 em Brasília.
    clock: FakeClock = field(
        default_factory=lambda: FakeClock(datetime(2027, 1, 11, 1, 30, tzinfo=UTC))
    )

    def __post_init__(self) -> None:
        links = FakeSignupLinkIssuer()
        self._request = RequestSignupUseCase(
            signups=self.signups,
            accounts=self.accounts,
            link_issuer=links,
            email_sender=self.sender,
            id_generator=FakeIdGenerator(),
            clock=self.clock,
            limits=SignupLimits(per_origin=4, per_email=2, window=SIGNUP_WINDOW),
            link_ttl=timedelta(hours=72),
            terms_version=_TERMOS,
            base_url=f"{_BASE}/",
        )
        self._confirm = ConfirmSignupUseCase(
            signups=self.signups,
            accounts=self.accounts,
            link_issuer=links,
            plan=Plan(Money(Decimal(10)), trial_days=14, overdue_grace_days=7),
            clock=self.clock,
        )

    def pede(
        self,
        email: str = "ze@cantina.com",
        *,
        origem: str = "10.0.0.1",
        termos: str = _TERMOS,
        nome: str = "Cantina http://golpe.test",
    ) -> None:
        self._request.execute(RequestSignupCommand(nome, "Zé", email, termos, origem))

    def confirma(self, token: str = "link-1") -> ConfirmedSignupResult:
        return self._confirm.execute(ConfirmSignupCommand(token))


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


def test_o_pedido_nao_cria_conta_nem_teste_e_guarda_o_aceite(mundo: _Mundo) -> None:
    mundo.pede(" ZE@Cantina.com ")

    assert (mundo.accounts.restaurants, mundo.signups.subscriptions.subscriptions) == ({}, {})
    (gravado,) = mundo.signups.signups.values()
    assert (gravado.owner_name, gravado.owner_email) == ("Zé", "ze@cantina.com")
    assert (gravado.terms_version, gravado.accepted_at) == (_TERMOS, mundo.clock.now())
    assert (gravado.expires_at, gravado.confirmed_at) == (
        mundo.clock.now() + timedelta(hours=72),
        None,
    )
    assert gravado.link_fingerprint == "fp::link-1"
    (mensagem,) = mundo.sender.sent
    assert mensagem.to == "ze@cantina.com"
    assert f"{_BASE}/confirmar-cadastro?token=link-1\n" in mensagem.body_text


def test_com_conta_ou_sem_o_trabalho_e_o_mesmo_e_so_o_texto_do_email_muda() -> None:
    livre, usado = _Mundo(), _Mundo()

    livre.pede()
    usado.pede(_COM_CONTA)

    assert (livre.accounts.calls, livre.signups.calls) == (["check_email"], ["register"])
    assert (usado.accounts.calls, usado.signups.calls) == (["check_email"], ["register"])
    assert (len(livre.sender.sent), len(usado.sender.sent)) == (1, 1)
    assert livre.sender.sent[0].subject == usado.sender.sent[0].subject
    aviso = usado.sender.sent[0]
    assert aviso.to == _COM_CONTA
    assert "link-1" not in aviso.body_text
    assert f"{_BASE}/login\n" in aviso.body_text
    assert f"{_BASE}/esqueci-senha\n" in aviso.body_text


@pytest.mark.parametrize("email", ["ze@cantina.com", _COM_CONTA])
def test_nada_do_que_foi_digitado_vai_no_email(mundo: _Mundo, email: str) -> None:
    mundo.pede(email)

    (mensagem,) = mundo.sender.sent
    assert "golpe" not in mensagem.body_text + mensagem.subject
    assert "Zé" not in mensagem.body_text


@pytest.mark.parametrize("email", ["ze@cantina.com", _COM_CONTA])
def test_a_falha_do_envio_e_absorvida_e_o_log_nao_tem_o_endereco(
    mundo: _Mundo, email: str, caplog: pytest.LogCaptureFixture
) -> None:
    mundo.sender.start_failing(EmailSenderFailure(f"caixa {email} recusou link-1"))

    with caplog.at_level(logging.ERROR):
        mundo.pede(email)

    assert "EmailSenderFailure" in caplog.text
    assert email not in caplog.text
    assert "link-1" not in caplog.text


@pytest.mark.parametrize("email", ["ze@cantina.com", _COM_CONTA])
def test_o_limite_por_email_e_o_mesmo_com_conta_e_sem(mundo: _Mundo, email: str) -> None:
    mundo.pede(email, origem="a")
    mundo.pede(email.upper(), origem="b")

    with pytest.raises(TooManySignupsError):
        mundo.pede(email, origem="c")
    enviadas = mundo.sender.sent

    mundo.clock.advance(SIGNUP_WINDOW)
    mundo.pede(email, origem="c")
    assert mundo.sender.sent[:-1] == enviadas


def test_o_limite_por_origem_vale_para_emails_diferentes(mundo: _Mundo) -> None:
    for n in range(4):
        mundo.pede(f"dono{n}@x.com")

    with pytest.raises(TooManySignupsError):
        mundo.pede("outro@x.com")
    mundo.pede("outro@x.com", origem="10.0.0.2")


def test_termos_de_outra_versao_sao_recusados_antes_de_tudo(mundo: _Mundo) -> None:
    with pytest.raises(TermsVersionOutdatedError):
        mundo.pede(termos="2026-01")
    assert (mundo.accounts.calls, mundo.signups.calls, mundo.sender.sent) == ([], [], ())


@pytest.mark.parametrize("caso", [{"nome": " "}, {"email": "sem-arroba"}])
def test_dado_invalido_nao_grava_nem_envia(mundo: _Mundo, caso: dict[str, str]) -> None:
    with pytest.raises(InvalidSignupError):
        mundo.pede(**caso)
    assert (mundo.signups.calls, mundo.sender.sent) == ([], ())


def test_a_confirmacao_cria_restaurante_dono_e_teste_que_conta_a_partir_dela(
    mundo: _Mundo,
) -> None:
    mundo.pede()
    mundo.clock.advance(timedelta(days=1))

    link = mundo.confirma().setup_link

    (tenant_id,) = mundo.signups.signups
    assert mundo.accounts.restaurants == {
        tenant_id: ("Cantina http://golpe.test", "ze@cantina.com")
    }
    # O dono leva para a conta o nome que deu no cadastro (issue #437).
    assert mundo.accounts.owner_names == {tenant_id: mundo.signups.signups[tenant_id].owner_name}
    # Confirmado no dia 11 de Brasília: mais 14 dias.
    assert mundo.signups.subscriptions.subscriptions == {
        tenant_id: Subscription(tenant_id, trial_ends_on=date(2027, 1, 25))
    }
    assert mundo.signups.signups[tenant_id].confirmed_at == mundo.clock.now()
    assert link == f"{_BASE}/definir-senha?token=senha-{tenant_id}"


def _usado(mundo: _Mundo) -> None:
    mundo.confirma()


def _vencido(mundo: _Mundo) -> None:
    mundo.clock.advance(timedelta(hours=72))


def _ganhou_conta(mundo: _Mundo) -> None:
    mundo.accounts.registered.add("ze@cantina.com")


def _outro_cadastro_confirmado(mundo: _Mundo) -> None:
    mundo.pede()
    mundo.confirma("link-2")


@pytest.mark.parametrize("antes", [_usado, _vencido, _ganhou_conta, _outro_cadastro_confirmado])
def test_o_link_que_nao_vale_mais_tem_uma_recusa_so_e_nao_grava(
    mundo: _Mundo, antes: Callable[[_Mundo], None]
) -> None:
    mundo.pede()
    antes(mundo)
    restaurantes = dict(mundo.accounts.restaurants)
    testes = dict(mundo.signups.subscriptions.subscriptions)

    with pytest.raises(InvalidSignupLinkError) as recusa:
        mundo.confirma()
    with pytest.raises(InvalidSignupLinkError) as chute:
        mundo.confirma("nunca-emitido")

    assert str(recusa.value) == str(chute.value)
    assert mundo.accounts.restaurants == restaurantes
    assert mundo.signups.subscriptions.subscriptions == testes


def test_o_cadastro_apagado_no_meio_da_confirmacao_nao_cria_restaurante(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A limpeza de outro pedido pode levar o cadastro entre a leitura e a gravação."""
    mundo.pede()
    lido = mundo.signups.find_by_fingerprint("fp::link-1")
    monkeypatch.setattr(mundo.signups, "find_by_fingerprint", lambda _fp: lido)
    mundo.signups.signups.clear()

    with pytest.raises(InvalidSignupLinkError):
        mundo.confirma()
    assert mundo.accounts.restaurants == {}


def test_a_falha_entre_as_duas_escritas_deixa_so_o_teste_e_o_mesmo_link_completa(
    mundo: _Mundo,
) -> None:
    mundo.pede()
    mundo.accounts.fail_open_with = RuntimeError("identity fora")
    with pytest.raises(RuntimeError, match="identity fora"):
        mundo.confirma()
    assert mundo.accounts.restaurants == {}

    mundo.accounts.fail_open_with = None
    mundo.clock.advance(timedelta(days=1))
    mundo.confirma()

    (tenant_id,) = mundo.accounts.restaurants
    assert mundo.signups.subscriptions.subscriptions == {
        tenant_id: Subscription(tenant_id, trial_ends_on=date(2027, 1, 25))
    }


def test_as_credenciais_nao_aparecem_no_repr() -> None:
    assert "segredo" not in repr(ConfirmSignupCommand("segredo"))
    assert "segredo" not in repr(ConfirmedSignupResult("segredo"))
