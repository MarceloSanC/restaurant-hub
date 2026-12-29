"""Corrigir o dono pendente enquanto o link antigo é usado, contra PostgreSQL real (issue #451).

ADR 0.0.0040. O fake não prova corrida; aqui a intercalação é forçada, com uma das partes parada
dentro da própria unidade de trabalho:

- **a pessoa define a senha primeiro** — a correção espera e é recusada: a conta já é de alguém;
- **a redefinição pública do endereço antigo entra no meio** — a emissão espera a correção,
  descobre que o e-mail mudou e se desfaz: nenhum link vai para o endereço errado.
"""

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.identity.adapters.out.postgres.password_setup_token_repository import (
    PostgresPasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.session_repository import (
    PostgresSessionRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_of_work import (
    PostgresUnitOfWork,
)
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.application.dtos.commands import (
    CorrectOwnerEmailCommand,
    RequestPasswordResetCommand,
    SetPasswordWithTokenCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SetupTokenId,
)
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import AccountNotPendingError
from restaurant_hub.features.identity.application.use_cases.correct_owner_email import (
    CorrectOwnerEmailUseCase,
)
from restaurant_hub.features.identity.application.use_cases.request_password_reset import (
    RequestPasswordResetUseCase,
)
from restaurant_hub.features.identity.application.use_cases.set_password_with_token import (
    SetPasswordWithTokenUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.new_password import NewPassword
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.attempts import ORIGIN, open_gate
from tests.fakes.features.identity.fake_password_hasher import FakePasswordHasher
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.stub_action_authorizers import (
    TEST_ACTOR_ID,
    RecordingActionAuthorizer,
)
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.integration

_AGORA = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
_ESPERA = 10  # segundos — teto de toda espera entre threads: o teste falha em vez de travar
_SONDAGEM = 0.05
_REST = RestaurantId("rest-a")
_DONO = UserId("dono-errado")
_ERRADO = Email("errado@x.com")
_CERTO = Email("certo@x.com")
_BASE_URL = "https://app.exemplo.com"


class _UsuariosQueSeguram(PostgresUserRepository):
    """Grava o e-mail ou a senha e segura a transação aberta até o teste liberar."""

    def __init__(self, engine: Engine) -> None:
        super().__init__(engine)
        self.gravou = threading.Event()
        self.liberar = threading.Event()

    def update_email(self, user: User) -> None:
        super().update_email(user)
        self._segurar()

    def set_password_hash(self, user_id: UserId, password_hash: PasswordHash) -> None:
        super().set_password_hash(user_id, password_hash)
        self._segurar()

    def _segurar(self) -> None:
        self.gravou.set()
        assert self.liberar.wait(_ESPERA)


class _Cenario:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.issuer = FakeSetupTokenIssuer()
        self.ids = FakeIdGenerator()
        self.caixa = RecordingEmailSender()
        PostgresRestaurantRepository(engine).add(Restaurant(id=_REST, name="Cantina"))
        PostgresUserRepository(engine).add(
            User(id=_DONO, email=_ERRADO, role=Role.OWNER, tenant_id=_REST), PasswordHash("!")
        )
        emitido = self.issuer.issue()
        self.link_errado = emitido.value
        PostgresPasswordSetupTokenRepository(engine).add(
            PasswordSetupToken(
                id=SetupTokenId("convite-errado"),
                user_id=_DONO,
                purpose=SetupTokenPurpose.INVITATION,
                token_fingerprint=emitido.fingerprint,
                issued_at=_AGORA,
                expires_at=_AGORA + timedelta(hours=72),
            )
        )

    def corrigir(self, users: PostgresUserRepository | None = None) -> None:
        CorrectOwnerEmailUseCase(
            users=users or PostgresUserRepository(self.engine),
            tokens=PostgresPasswordSetupTokenRepository(self.engine),
            token_issuer=self.issuer,
            email_sender=self.caixa,
            id_generator=self.ids,
            clock=FakeClock(_AGORA),
            invitation_ttl=timedelta(hours=72),
            base_url=_BASE_URL,
            unit_of_work=PostgresUnitOfWork(self.engine),
            authorizer=RecordingActionAuthorizer(),
        ).execute(
            CorrectOwnerEmailCommand(
                actor_id=TEST_ACTOR_ID, restaurant_id=_REST, user_id=_DONO, email=_CERTO
            )
        )

    def definir_senha(self, users: PostgresUserRepository) -> None:
        SetPasswordWithTokenUseCase(
            users=users,
            sessions=PostgresSessionRepository(self.engine),
            tokens=PostgresPasswordSetupTokenRepository(self.engine),
            token_issuer=self.issuer,
            hasher=FakePasswordHasher(),
            clock=FakeClock(_AGORA),
            unit_of_work=PostgresUnitOfWork(self.engine),
        ).execute(
            SetPasswordWithTokenCommand(
                token=self.link_errado, new_password=NewPassword("s3nha-de-teste")
            )
        )

    def pedir_redefinicao(self) -> None:
        RequestPasswordResetUseCase(
            users=PostgresUserRepository(self.engine),
            tokens=PostgresPasswordSetupTokenRepository(self.engine),
            token_issuer=self.issuer,
            email_sender=self.caixa,
            id_generator=self.ids,
            clock=FakeClock(_AGORA),
            reset_ttl=timedelta(minutes=30),
            base_url=_BASE_URL,
            unit_of_work=PostgresUnitOfWork(self.engine),
            attempts=open_gate(),
        ).execute(RequestPasswordResetCommand(email=_ERRADO, origin=ORIGIN))

    def email(self) -> str:
        dono = PostgresUserRepository(self.engine).find_by_id(_DONO)
        assert dono is not None
        return dono.email.value

    def abertos(self) -> list[str]:
        with self.engine.connect() as conexao:
            linhas = conexao.execute(
                text("SELECT purpose FROM password_setup_tokens WHERE consumed_at IS NULL")
            )
            return [linha.purpose for linha in linhas]


@pytest.fixture
def cenario(banco_limpo: Engine) -> _Cenario:
    return _Cenario(banco_limpo)


def _em_thread(alvo: Callable[[], object]) -> tuple[threading.Thread, list[BaseException]]:
    erros: list[BaseException] = []

    def rodar() -> None:
        try:
            alvo()
        except BaseException as erro:
            erros.append(erro)

    return threading.Thread(target=rodar), erros


def _esperar_bloqueio(engine: Engine) -> None:
    """Até alguma sessão do banco esperar lock ao gravar em `password_setup_tokens`."""
    limite = time.monotonic() + _ESPERA
    consulta = text(
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
        "AND wait_event_type = 'Lock' AND query ILIKE '%password_setup_tokens%'"
    )
    while time.monotonic() < limite:
        with engine.connect() as conexao:
            if conexao.execute(consulta).scalar_one():
                return
        time.sleep(_SONDAGEM)
    pytest.fail("a segunda ação não esperou a primeira")


def _uma_dentro_da_outra(
    cenario: _Cenario,
    segurador: _UsuariosQueSeguram,
    primeira: Callable[[], object],
    segunda: Callable[[], object],
) -> tuple[list[BaseException], list[BaseException]]:
    """Roda `segunda` com `primeira` parada antes do commit; devolve os erros de cada uma."""
    thread_1, erros_1 = _em_thread(primeira)
    thread_2, erros_2 = _em_thread(segunda)
    thread_1.start()
    try:
        assert segurador.gravou.wait(_ESPERA)
        thread_2.start()
        _esperar_bloqueio(cenario.engine)
    finally:
        segurador.liberar.set()
    thread_1.join(_ESPERA)
    thread_2.join(_ESPERA)
    return erros_1, erros_2


def test_quem_definiu_a_senha_primeiro_fica_com_a_conta(cenario: _Cenario) -> None:
    segurador = _UsuariosQueSeguram(cenario.engine)

    da_senha, da_correcao = _uma_dentro_da_outra(
        cenario,
        segurador,
        lambda: cenario.definir_senha(segurador),
        cenario.corrigir,
    )

    assert da_senha == []
    assert [type(e) for e in da_correcao] == [AccountNotPendingError]
    assert (cenario.email(), cenario.abertos(), cenario.caixa.sent) == ("errado@x.com", [], ())


def test_a_redefinicao_do_endereco_antigo_nao_escapa_da_correcao(cenario: _Cenario) -> None:
    segurador = _UsuariosQueSeguram(cenario.engine)

    da_correcao, da_redefinicao = _uma_dentro_da_outra(
        cenario,
        segurador,
        lambda: cenario.corrigir(segurador),
        cenario.pedir_redefinicao,
    )

    assert (da_correcao, da_redefinicao) == ([], [])
    assert cenario.email() == "certo@x.com"
    assert cenario.abertos() == ["invitation"]
    assert [m.to for m in cenario.caixa.sent] == ["certo@x.com"]
