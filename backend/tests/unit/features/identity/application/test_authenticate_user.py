"""Testes do use case `authenticate_user` — concept CA6, CA7, CA15."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthenticateUserCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    InvalidCredentialsError,
    TooManyAttemptsError,
)
from restaurant_hub.features.identity.application.use_cases._attempt_limit import (
    AttemptGate,
    AttemptLimits,
)
from restaurant_hub.features.identity.application.use_cases.authenticate_user import (
    AuthenticateUserUseCase,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.new_password import MIN_PASSWORD_LENGTH
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.attempts import ORIGIN, open_gate
from tests.fakes.features.identity.fake_password_hasher import FakePasswordHasher
from tests.fakes.features.identity.fake_token_issuer import FakeTokenIssuer
from tests.fakes.features.identity.in_memory_session_repository import (
    InMemorySessionRepository,
)
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.fake_request_limiter import RETRY_AFTER, FakeRequestLimiter

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 7, 18, 12, 0, tzinfo=UTC)
_ACCESS_TTL = timedelta(minutes=15)
_REFRESH_TTL = timedelta(days=7)
_SESSION_UUID = UUID("44444444-4444-4444-4444-444444444444")
_USER_ID = UserId("user-1")
_SENHA = "s3nha"


class _Fixture:
    def __init__(self, *, com_usuario: bool = True, attempts: AttemptGate | None = None) -> None:
        self.users = InMemoryUserRepository()
        self.sessions = InMemorySessionRepository()
        self.hasher = FakePasswordHasher()
        self.issuer = FakeTokenIssuer()
        self.clock = FakeClock(_NOW)
        self.user = User(
            id=_USER_ID,
            email=Email("dono@x.com"),
            role=Role.OWNER,
            tenant_id=RestaurantId("rest-1"),
        )
        if com_usuario:
            self.users.add(self.user, self.hasher.hash(_SENHA))
        self.use_case = AuthenticateUserUseCase(
            self.users,
            self.sessions,
            self.hasher,
            self.issuer,
            FakeIdGenerator([_SESSION_UUID]),
            self.clock,
            _ACCESS_TTL,
            _REFRESH_TTL,
            open_gate() if attempts is None else attempts,
        )


def _command(senha: str = _SENHA, email: str = "dono@x.com") -> AuthenticateUserCommand:
    return AuthenticateUserCommand(email=Email(email), plain_password=senha, origin=ORIGIN)


def test_login_valido_emite_par_de_tokens() -> None:
    """CA6 — caminho feliz."""
    fixture = _Fixture()

    result = fixture.use_case.execute(_command())

    assert result.user_id == _USER_ID
    assert result.access_token
    assert result.refresh_token
    assert result.access_token_expires_at == _NOW + _ACCESS_TTL
    assert result.refresh_token_expires_at == _NOW + _REFRESH_TTL


def test_login_valido_persiste_sessao_ativa_com_o_fingerprint_do_token_emitido() -> None:
    """CA6 — a correspondência é recomputada pelo caminho que a 2.4 vai percorrer.

    Comparar `session.refresh_token_fingerprint` com o campo do token emitido
    passaria mesmo num adapter que derivasse o fingerprint de dois jeitos
    diferentes na emissão e na consulta. Aqui derivamos do **valor devolvido ao
    cliente**, que é como a 2.4 localiza a sessão no refresh.
    """
    fixture = _Fixture()

    result = fixture.use_case.execute(_command())

    esperado = fixture.issuer.fingerprint(result.refresh_token)
    session = fixture.sessions.find_by_fingerprint(esperado)
    assert session is not None
    assert session.user_id == _USER_ID
    assert session.is_active(_NOW) is True
    assert session.issued_at == _NOW
    assert session.expires_at == _NOW + _REFRESH_TTL
    assert session.revoked_at is None


def test_sessao_carrega_o_id_gerado_e_as_claims_referenciam_a_sessao() -> None:
    """`session_id` nas claims é o gancho que fecha a janela residual na 2.4."""
    fixture = _Fixture()

    fixture.use_case.execute(_command())

    assert fixture.issuer.issued_claims[0].session_id == str(_SESSION_UUID)
    assert fixture.issuer.issued_claims[0].subject == _USER_ID
    assert fixture.issuer.issued_claims[0].expires_at == _NOW + _ACCESS_TTL


def test_claims_carregam_papel_e_tenant_do_usuario() -> None:
    """Evita que o guard da 2.4 tenha de reconsultar o banco a cada requisição."""
    fixture = _Fixture()

    fixture.use_case.execute(_command())

    claims = fixture.issuer.issued_claims[0]
    assert claims.role is Role.OWNER
    assert claims.tenant_id == RestaurantId("rest-1")


def test_valor_do_refresh_token_nunca_chega_ao_repositorio_de_sessao() -> None:
    """CA15 — um dump do banco não pode devolver refresh token utilizável."""
    fixture = _Fixture()

    result = fixture.use_case.execute(_command())

    for session in fixture.sessions.sessions.values():
        assert result.refresh_token not in vars(session).values()
        assert session.refresh_token_fingerprint != result.refresh_token


def test_senha_errada_e_rejeitada_sem_criar_sessao() -> None:
    """CA7."""
    fixture = _Fixture()

    with pytest.raises(InvalidCredentialsError):
        fixture.use_case.execute(_command(senha="errada"))

    assert fixture.sessions.sessions == {}


def test_email_inexistente_e_rejeitado_sem_criar_sessao() -> None:
    """CA7."""
    fixture = _Fixture(com_usuario=False)

    with pytest.raises(InvalidCredentialsError):
        fixture.use_case.execute(_command())

    assert fixture.sessions.sessions == {}


def test_email_inexistente_e_senha_errada_sao_indistinguiveis() -> None:
    """CA7 — mesmo tipo E mesma mensagem, para não vazar quais contas existem."""
    inexistente = _Fixture(com_usuario=False)
    senha_errada = _Fixture()

    with pytest.raises(InvalidCredentialsError) as erro_inexistente:
        inexistente.use_case.execute(_command())
    with pytest.raises(InvalidCredentialsError) as erro_senha:
        senha_errada.use_case.execute(_command(senha="errada"))

    assert type(erro_inexistente.value) is type(erro_senha.value)
    assert str(erro_inexistente.value) == str(erro_senha.value)


def test_email_inexistente_ainda_paga_o_custo_da_verificacao() -> None:
    """CA7 — a defesa contra enumeração por tempo de resposta.

    Sem esta chamada, o caminho "e-mail não existe" retorna em microssegundos
    enquanto "senha errada" paga o argon2 inteiro. A diferença é medível de fora
    e revela quais e-mails estão cadastrados — mesmo com a mensagem idêntica.
    """
    fixture = _Fixture(com_usuario=False)

    with pytest.raises(InvalidCredentialsError):
        fixture.use_case.execute(_command())

    assert fixture.hasher.verify_calls == 1


def test_verificacao_do_email_inexistente_usa_o_hash_dummy_do_port() -> None:
    """CA7 — o use case verifica contra `dummy_hash()`, não contra um hash qualquer.

    Contar chamadas não basta: qualquer string faria o contador subir. E um hash
    arbitrário é pior do que inútil aqui — o argon2 real rejeita hash malformado
    de imediato, **sem rodar o KDF**, o que reabre exatamente o oráculo de tempo
    que esta defesa fecha. Por isso a asserção é sobre o argumento recebido.
    """
    fixture = _Fixture(com_usuario=False)

    with pytest.raises(InvalidCredentialsError):
        fixture.use_case.execute(_command())

    assert fixture.hasher.verify_args == [(_SENHA, fixture.hasher.dummy_hash())]


def test_hash_guardado_e_o_usado_na_verificacao() -> None:
    """Fecha o ciclo com `create_user`: o que foi gravado autentica de fato."""
    fixture = _Fixture()
    guardado = fixture.users.password_hashes[_USER_ID]

    assert guardado == PasswordHash("hashed::s3nha")
    assert fixture.use_case.execute(_command()).user_id == _USER_ID


def test_logins_sucessivos_abrem_sessoes_distintas() -> None:
    """Cada login é uma sessão própria — é o que permite revogar uma sem as outras."""
    fixture = _Fixture()

    primeiro = fixture.use_case.execute(_command())
    segundo = fixture.use_case.execute(_command())

    assert primeiro.refresh_token != segundo.refresh_token
    assert len(fixture.sessions.sessions) == len({primeiro.refresh_token, segundo.refresh_token})


def test_conta_desativada_e_indistinguivel_de_senha_errada() -> None:
    """Issue #259 (ADR 0.0.0036) — com a senha **certa**: mesma exceção, mesma mensagem, o
    mesmo custo de verificação, e nenhuma sessão."""
    desativada, senha_errada = _Fixture(), _Fixture()
    desativada.users.update_active(desativada.user.deactivate())

    with pytest.raises(InvalidCredentialsError) as erro_desativada:
        desativada.use_case.execute(_command())
    with pytest.raises(InvalidCredentialsError) as erro_senha:
        senha_errada.use_case.execute(_command(senha="errada"))

    assert str(erro_desativada.value) == str(erro_senha.value)
    assert desativada.hasher.verify_calls == senha_errada.hasher.verify_calls == 1
    assert desativada.sessions.sessions == {}


def test_conta_reativada_entra_com_a_senha_que_tinha() -> None:
    fixture = _Fixture()
    fixture.users.update_active(fixture.user.deactivate())
    fixture.users.update_active(fixture.user.reactivate())

    assert fixture.use_case.execute(_command()).user_id == _USER_ID


# ---------------------------------------------------------------------------
# Issue #425 — limite de tentativas (ADR 0.0.0038)
# ---------------------------------------------------------------------------


def _com_limite(per_origin: int = 100, per_account: int = 2, **kwargs: bool) -> _Fixture:
    gate = AttemptGate(FakeRequestLimiter(), AttemptLimits(per_origin, per_account))
    return _Fixture(attempts=gate, **kwargs)


def _tenta(fixture: _Fixture, senha: str, email: str = "dono@x.com", origem: str = ORIGIN) -> str:
    """O nome do que aconteceu: a exceção, ou `ok`."""
    try:
        fixture.use_case.execute(
            AuthenticateUserCommand(email=Email(email), plain_password=senha, origin=origem)
        )
    except (InvalidCredentialsError, TooManyAttemptsError) as exc:
        return f"{type(exc).__name__}: {exc}"
    return "ok"


def test_acima_do_limite_nem_a_senha_certa_entra_e_nada_e_conferido() -> None:
    fixture = _com_limite()
    for _ in range(2):
        _tenta(fixture, "errada")
    conferidas = fixture.hasher.verify_calls

    with pytest.raises(TooManyAttemptsError) as recusa:
        fixture.use_case.execute(_command())

    assert recusa.value.retry_after == RETRY_AFTER
    assert fixture.hasher.verify_calls == conferidas


def test_a_sequencia_de_respostas_e_a_mesma_com_conta_e_sem() -> None:
    com_conta, sem_conta = _com_limite(), _com_limite(com_usuario=False)

    sequencias = [[_tenta(f, "errada") for _ in range(4)] for f in (com_conta, sem_conta)]

    assert sequencias[0] == sequencias[1]
    assert [s.partition(":")[0] for s in sequencias[0]] == [
        "InvalidCredentialsError",
        "InvalidCredentialsError",
        "TooManyAttemptsError",
        "TooManyAttemptsError",
    ]


def test_quem_so_sabe_o_email_nao_tranca_a_conta_de_outro_lugar() -> None:
    fixture = _com_limite()
    for _ in range(5):
        _tenta(fixture, "errada", origem="198.51.100.9")

    assert _tenta(fixture, _SENHA) == "ok"


def test_o_email_em_outra_caixa_conta_como_o_mesmo() -> None:
    fixture = _com_limite()
    _tenta(fixture, "errada", email="DONO@x.com")
    _tenta(fixture, "errada", email=" dono@X.com ")

    assert _tenta(fixture, _SENHA).startswith("TooManyAttemptsError")


def test_a_origem_no_limite_recusa_qualquer_email_e_nao_conta_o_que_recusou() -> None:
    limiter = FakeRequestLimiter()
    fixture = _Fixture(attempts=AttemptGate(limiter, AttemptLimits(per_origin=1, per_account=9)))
    _tenta(fixture, "errada", email="um@x.com")

    assert _tenta(fixture, _SENHA).startswith("TooManyAttemptsError")
    assert not [chave for chave in limiter.hits if "dono@x.com" in chave]


def test_quem_tem_senha_curta_de_antes_da_regra_continua_entrando() -> None:
    assert len(_SENHA) < MIN_PASSWORD_LENGTH
    assert _tenta(_Fixture(), _SENHA) == "ok"
