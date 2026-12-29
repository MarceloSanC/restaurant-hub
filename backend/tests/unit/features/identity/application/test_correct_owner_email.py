"""Corrigir o e-mail de um dono pendente, com o autorizador de produção (issue #451, ADR 0.0.0040).

O mundo é o de `test_user_accounts.py`: `dono-convidado` é o dono que ainda não definiu a senha, e
o convite dele já venceu. Recusa é medida também pelo estado: nem o e-mail nem os links mudam, e
nenhuma mensagem sai. As corridas com a definição de senha e com a redefinição pública são de
integração.
"""

import logging
from datetime import timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import CorrectOwnerEmailCommand
from restaurant_hub.features.identity.application.dtos.identifiers import SetupTokenId
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import (
    AccountNotPendingError,
    EmailAlreadyRegisteredError,
    InvitationNotSentError,
    PermissionDeniedError,
    UserNotFoundError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.correct_owner_email import (
    CorrectOwnerEmailUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import RecordingEmailSender
from tests.unit.features.identity.application.test_user_accounts import (
    _A,
    _ADMIN,
    _AGORA,
    _B,
    _Mundo,
)

pytestmark = pytest.mark.unit

_PENDENTE = UserId("dono-convidado")
_TTL = timedelta(hours=72)


class _Plataforma:
    def __init__(self) -> None:
        self.mundo = _Mundo()
        self.issuer = FakeSetupTokenIssuer()
        self.caixa = RecordingEmailSender()
        self.use_case = CorrectOwnerEmailUseCase(
            users=self.mundo.users,
            tokens=self.mundo.tokens,
            token_issuer=self.issuer,
            email_sender=self.caixa,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(_AGORA),
            invitation_ttl=_TTL,
            base_url="https://app.exemplo.com",
            unit_of_work=InMemoryUnitOfWork(self.mundo.users, self.mundo.tokens),
            authorizer=AuthorizeActionUseCase(users=self.mundo.users, units=self.mundo.units),
        )

    def abertos(self) -> set[str]:
        return {t.id for t in self.mundo.tokens.tokens.values() if t.consumed_at is None}

    def pedir_redefinicao(self, conta: UserId) -> None:
        """A redefinição que quem recebeu o convite errado pode ter pedido pela rota pública."""
        self.mundo.tokens.add(
            PasswordSetupToken(
                id=SetupTokenId("reset"),
                user_id=conta,
                purpose=SetupTokenPurpose.PASSWORD_RESET,
                token_fingerprint="tfp::reset",
                issued_at=_AGORA,
                expires_at=_AGORA + timedelta(minutes=30),
            )
        )

    def estado(self) -> object:
        return (
            {u.id: u.email.value for u in self.mundo.users.users.values()},
            self.abertos(),
            len(self.caixa.sent),
        )


@pytest.fixture
def plataforma() -> _Plataforma:
    return _Plataforma()


def _command(
    email: str = "certo@x.com",
    *,
    alvo: UserId = _PENDENTE,
    restaurante: RestaurantId = _A,
    ator: UserId = _ADMIN,
    acesso: RestaurantId | None = None,
) -> CorrectOwnerEmailCommand:
    return CorrectOwnerEmailCommand(
        actor_id=ator,
        restaurant_id=restaurante,
        user_id=alvo,
        email=Email(email),
        acting_tenant_id=acesso,
    )


def test_troca_o_email_mata_todo_link_anterior_e_convida_o_endereco_certo(
    plataforma: _Plataforma,
) -> None:
    plataforma.pedir_redefinicao(_PENDENTE)
    contas_antes = len(plataforma.mundo.users.users)

    result = plataforma.use_case.execute(_command())

    assert (result.id, result.email.value, result.role.value) == (
        _PENDENTE,
        "certo@x.com",
        "owner",
    )
    assert plataforma.mundo.users.users[_PENDENTE].email.value == "certo@x.com"
    assert len(plataforma.mundo.users.users) == contas_antes
    # Do dono só o convite novo está aberto; o convite de outra conta não foi tocado.
    (novo,) = plataforma.abertos() - {"convite-func-1"}
    assert novo not in {"reset", "convite-dono-convidado"}
    assert "convite-func-1" in plataforma.abertos()
    (mensagem,) = plataforma.caixa.sent
    assert mensagem.to == "certo@x.com"
    valor = mensagem.body_text.partition("token=")[2].split()[0]
    convite = plataforma.mundo.tokens.find_by_fingerprint(plataforma.issuer.fingerprint(valor))
    assert convite is not None
    assert (convite.id, convite.user_id, convite.purpose) == (
        novo,
        _PENDENTE,
        SetupTokenPurpose.INVITATION,
    )
    assert convite.expires_at == _AGORA + _TTL


def test_o_mesmo_endereco_reenvia_o_convite(plataforma: _Plataforma) -> None:
    plataforma.use_case.execute(_command("dono-convidado@x.com"))
    plataforma.use_case.execute(_command("dono-convidado@x.com"))

    assert [m.to for m in plataforma.caixa.sent] == ["dono-convidado@x.com"] * 2
    assert len(plataforma.abertos() - {"convite-func-1"}) == 1


@pytest.mark.parametrize(
    ("command", "erro"),
    [
        pytest.param(_command(alvo=UserId("dono")), AccountNotPendingError, id="ja-tem-senha"),
        pytest.param(_command(alvo=UserId("func-1")), UserNotFoundError, id="nao-e-dono"),
        pytest.param(_command(restaurante=_B), UserNotFoundError, id="outro-restaurante"),
        pytest.param(_command(alvo=UserId("fantasma")), UserNotFoundError, id="inexistente"),
        pytest.param(_command("dono-b@x.com"), EmailAlreadyRegisteredError, id="email-de-outro"),
        # Quem já tem senha recebe a recusa dela, seja o e-mail pedido de alguém ou não.
        pytest.param(
            _command("dono-b@x.com", alvo=UserId("dono")),
            AccountNotPendingError,
            id="ja-tem-senha-e-email-de-outro",
        ),
        pytest.param(_command(ator=UserId("dono")), PermissionDeniedError, id="o-dono"),
        pytest.param(_command(acesso=_A), PermissionDeniedError, id="admin-agindo-como-dono"),
    ],
)
def test_a_recusa_nao_muda_nada(
    plataforma: _Plataforma, command: CorrectOwnerEmailCommand, erro: type[Exception]
) -> None:
    antes = plataforma.estado()

    with pytest.raises(erro) as capturado:
        plataforma.use_case.execute(command)

    assert type(capturado.value) is erro
    assert plataforma.estado() == antes


def test_dono_pendente_desativado_nao_recebe_convite(plataforma: _Plataforma) -> None:
    """O link dele não funcionaria: `SetPasswordWithTokenUseCase` recusa conta desativada."""
    users = plataforma.mundo.users
    users.update_active(users.users[_PENDENTE].deactivate())
    antes = plataforma.estado()

    with pytest.raises(AccountNotPendingError):
        plataforma.use_case.execute(_command())

    assert plataforma.estado() == antes


def test_se_o_envio_falha_a_correcao_fica_e_repetir_reenvia(
    plataforma: _Plataforma, monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebrado(_: object) -> None:
        raise RuntimeError("provedor fora")

    with monkeypatch.context() as sem_provedor:
        sem_provedor.setattr(plataforma.caixa, "send", quebrado)
        with pytest.raises(InvitationNotSentError):
            plataforma.use_case.execute(_command())
    assert plataforma.mundo.users.users[_PENDENTE].email.value == "certo@x.com"

    plataforma.use_case.execute(_command())

    assert [m.to for m in plataforma.caixa.sent] == ["certo@x.com"]


def test_o_log_diz_quem_corrigiu_qual_conta_sem_os_enderecos(
    plataforma: _Plataforma, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        plataforma.use_case.execute(_command())

    (linha,) = [r.getMessage() for r in caplog.records if "corrigido" in r.getMessage()]
    assert (f"ator={_ADMIN}" in linha, f"conta={_PENDENTE}" in linha) == (True, True)
    assert "@" not in caplog.text
