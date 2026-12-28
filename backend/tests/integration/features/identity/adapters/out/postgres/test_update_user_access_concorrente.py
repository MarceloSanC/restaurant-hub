"""A edição de acesso contra PostgreSQL real (issue #328, ADR 0.0.0035 §4).

Três propriedades que o fake não prova:

- **a fila do restaurante** — dois rebaixamentos simultâneos de donos diferentes, com
  intercalação forçada: o segundo espera o primeiro e decide sobre o que ele gravou. Sem
  a fila, cada um enxergaria o outro dono e o restaurante ficaria sem nenhum — o controle
  no fim da classe mostra que é o que acontece com `lock_access_changes` desligado;
- **a fila não trava o resto** — criar usuário ou unidade no mesmo restaurante, que trava a
  mesma linha pela FK, não espera a edição;
- **tudo ou nada** — papel, vínculos e revogação de sessões somem juntos.

A desativação de conta (issue #259, ADR 0.0.0036) entra na **mesma** fila: desativar um dono
enquanto outro é desativado ou rebaixado é a mesma corrida, e some ou fica com as sessões.
"""

import threading
import time
from collections.abc import Callable, Sequence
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
from restaurant_hub.features.identity.adapters.out.postgres.unit_repository import (
    PostgresUnitRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.user_repository import (
    PostgresUserRepository,
)
from restaurant_hub.features.identity.application.dtos.commands import (
    ChangeAccountStatusCommand,
    UpdateUserAccessCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SessionId,
)
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    LastOwnerError,
    PermissionDeniedError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_account_status import (
    ChangeAccountStatusUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_user_access import (
    UpdateUserAccessUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)
from tests.fakes.shared.fake_clock import FakeClock

pytestmark = pytest.mark.integration

_AGORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
_ESPERA = 10  # segundos — teto de toda espera entre threads: o teste falha em vez de travar
_SONDAGEM = 0.05
_REST = RestaurantId("rest-a")
_DONOS = (UserId("dono-1"), UserId("dono-2"))
_ADMIN = UserId("adm")
_UNIDADE = UnitId("unit-a1")


class _FalhaInjetada(Exception):
    """Levantada pelo teste depois de a escrita chegar ao banco."""


class _QueSeguramAUnidade(PostgresUserRepository):
    """Grava o acesso e segura a transação aberta até o teste liberar."""

    def __init__(self, engine: Engine) -> None:
        super().__init__(engine)
        self.gravou = threading.Event()
        self.liberar = threading.Event()

    def update_access(self, user: User, memberships: Sequence[UnitMembership]) -> None:
        super().update_access(user, memberships)
        self._segurar()

    def update_active(self, user: User) -> None:
        super().update_active(user)
        self._segurar()

    def _segurar(self) -> None:
        self.gravou.set()
        assert self.liberar.wait(_ESPERA)


class _SemFila(PostgresUserRepository):
    """O controle: o repositório sem a trava."""

    def lock_access_changes(self, tenant_id: RestaurantId) -> None:
        return


class _QueSeguramSemFila(_QueSeguramAUnidade):
    def lock_access_changes(self, tenant_id: RestaurantId) -> None:
        return


class _QueFalhamDepoisDeGravar(PostgresUserRepository):
    def update_access(self, user: User, memberships: Sequence[UnitMembership]) -> None:
        super().update_access(user, memberships)
        raise _FalhaInjetada

    def update_active(self, user: User) -> None:
        super().update_active(user)
        raise _FalhaInjetada


def _editar(engine: Engine, users: PostgresUserRepository | None = None) -> UpdateUserAccessUseCase:
    usuarios = users if users is not None else PostgresUserRepository(engine)
    unidades = PostgresUnitRepository(engine)
    return UpdateUserAccessUseCase(
        users=usuarios,
        units=unidades,
        sessions=PostgresSessionRepository(engine),
        tokens=PostgresPasswordSetupTokenRepository(engine),
        clock=FakeClock(_AGORA),
        unit_of_work=PostgresUnitOfWork(engine),
        authorizer=AuthorizeActionUseCase(users=usuarios, units=unidades),
    )


def _rebaixar(alvo: UserId, *, ator: UserId = _ADMIN) -> UpdateUserAccessCommand:
    return UpdateUserAccessCommand(
        actor_id=ator,
        tenant_id=_REST,
        user_id=alvo,
        role=Role.EMPLOYEE,
        unit_ids=(_UNIDADE,),
        acting_tenant_id=_REST if ator == _ADMIN else None,
    )


def _situacao(
    engine: Engine, users: PostgresUserRepository | None = None
) -> ChangeAccountStatusUseCase:
    usuarios = users if users is not None else PostgresUserRepository(engine)
    return ChangeAccountStatusUseCase(
        users=usuarios,
        sessions=PostgresSessionRepository(engine),
        tokens=PostgresPasswordSetupTokenRepository(engine),
        clock=FakeClock(_AGORA),
        unit_of_work=PostgresUnitOfWork(engine),
        authorizer=AuthorizeActionUseCase(users=usuarios, units=PostgresUnitRepository(engine)),
    )


def _desativar(alvo: UserId, *, ator: UserId = _ADMIN) -> ChangeAccountStatusCommand:
    return ChangeAccountStatusCommand(
        actor_id=ator,
        tenant_id=_REST,
        user_id=alvo,
        active=False,
        acting_tenant_id=_REST if ator == _ADMIN else None,
    )


@pytest.fixture
def com_dois_donos(banco_limpo: Engine) -> Engine:
    """Dois donos ativos, cada um com uma sessão, e o admin que age como dono."""
    PostgresRestaurantRepository(banco_limpo).add(Restaurant(id=_REST, name="Cantina"))
    PostgresUnitRepository(banco_limpo).add(Unit(id=_UNIDADE, restaurant_id=_REST, name="Centro"))
    users = PostgresUserRepository(banco_limpo)
    users.add(
        User(id=_ADMIN, email=Email("adm@x.com"), role=Role.PLATFORM_ADMIN, tenant_id=None),
        PasswordHash("h"),
    )
    for dono in _DONOS:
        users.add(
            User(id=dono, email=Email(f"{dono}@x.com"), role=Role.OWNER, tenant_id=_REST),
            PasswordHash("h"),
        )
        PostgresSessionRepository(banco_limpo).add(
            Session(
                id=SessionId(f"sess-{dono}"),
                user_id=dono,
                refresh_token_fingerprint=f"fp::{dono}",
                issued_at=_AGORA,
                expires_at=_AGORA + timedelta(days=14),
            )
        )
    return banco_limpo


def _donos(engine: Engine) -> set[str]:
    """Os donos que conseguem entrar."""
    return {
        u.id
        for u in PostgresUserRepository(engine).list_by_tenant(_REST)
        if u.role is Role.OWNER and u.is_active
    }


def _em_thread(alvo: Callable[[], object]) -> tuple[threading.Thread, list[BaseException]]:
    erros: list[BaseException] = []

    def rodar() -> None:
        try:
            alvo()
        except BaseException as erro:
            erros.append(erro)

    return threading.Thread(target=rodar), erros


def _esperar_bloqueio(engine: Engine) -> None:
    """Até alguma sessão do banco esperar lock numa consulta a `restaurants`."""
    limite = time.monotonic() + _ESPERA
    consulta = text(
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
        "AND wait_event_type = 'Lock' AND query ILIKE '%restaurants%'"
    )
    while time.monotonic() < limite:
        with engine.connect() as conexao:
            if conexao.execute(consulta).scalar_one():
                return
        time.sleep(_SONDAGEM)
    pytest.fail("a segunda edição não esperou a primeira")


class TestDoisRebaixamentosSimultaneos:
    @pytest.mark.parametrize(
        ("segundo_ator", "recusa"),
        [
            pytest.param(_ADMIN, LastOwnerError, id="admin-tira-o-outro-dono"),
            pytest.param(_DONOS[0], PermissionDeniedError, id="o-rebaixado-tira-o-outro-dono"),
        ],
    )
    def test_o_segundo_espera_e_decide_sobre_o_que_o_primeiro_gravou(
        self, com_dois_donos: Engine, segundo_ator: UserId, recusa: type[Exception]
    ) -> None:
        segurador = _QueSeguramAUnidade(com_dois_donos)
        primeira, erros_da_primeira = _em_thread(
            lambda: _editar(com_dois_donos, segurador).execute(_rebaixar(_DONOS[0]))
        )
        segunda, erros_da_segunda = _em_thread(
            lambda: _editar(com_dois_donos).execute(_rebaixar(_DONOS[1], ator=segundo_ator))
        )

        primeira.start()
        try:
            assert segurador.gravou.wait(_ESPERA)
            segunda.start()
            _esperar_bloqueio(com_dois_donos)
        finally:
            segurador.liberar.set()
        primeira.join(_ESPERA)
        segunda.join(_ESPERA)

        assert erros_da_primeira == []
        assert [type(e) for e in erros_da_segunda] == [recusa]
        assert _donos(com_dois_donos) == {_DONOS[1]}

    def test_controle_sem_a_fila_o_restaurante_fica_sem_dono(self, com_dois_donos: Engine) -> None:
        """O cenário acima discrimina: sem a trava, os dois passam e não sobra dono."""
        segurador = _QueSeguramSemFila(com_dois_donos)
        primeira, erros = _em_thread(
            lambda: _editar(com_dois_donos, segurador).execute(_rebaixar(_DONOS[0]))
        )

        primeira.start()
        try:
            assert segurador.gravou.wait(_ESPERA)
            _editar(com_dois_donos, _SemFila(com_dois_donos)).execute(_rebaixar(_DONOS[1]))
        finally:
            segurador.liberar.set()
        primeira.join(_ESPERA)

        assert erros == []
        assert _donos(com_dois_donos) == set()


class TestDesativacaoSimultanea:
    """Issue #259 — a primeira desativa o dono 1; a segunda tenta tirar o dono 2."""

    @pytest.mark.parametrize(
        ("segunda_acao", "recusa"),
        [
            pytest.param(
                lambda e: _situacao(e).execute(_desativar(_DONOS[1])),
                LastOwnerError,
                id="desativar-o-outro",
            ),
            pytest.param(
                lambda e: _editar(e).execute(_rebaixar(_DONOS[1])),
                LastOwnerError,
                id="rebaixar-o-outro",
            ),
            pytest.param(
                lambda e: _situacao(e).execute(_desativar(_DONOS[1], ator=_DONOS[0])),
                InvalidAccessTokenError,
                id="o-desativado-desativa-o-outro",
            ),
        ],
    )
    def test_a_segunda_espera_e_decide_sobre_o_que_a_primeira_gravou(
        self,
        com_dois_donos: Engine,
        segunda_acao: Callable[[Engine], object],
        recusa: type[Exception],
    ) -> None:
        segurador = _QueSeguramAUnidade(com_dois_donos)
        primeira, erros_da_primeira = _em_thread(
            lambda: _situacao(com_dois_donos, segurador).execute(_desativar(_DONOS[0]))
        )
        segunda, erros_da_segunda = _em_thread(lambda: segunda_acao(com_dois_donos))

        primeira.start()
        try:
            assert segurador.gravou.wait(_ESPERA)
            segunda.start()
            _esperar_bloqueio(com_dois_donos)
        finally:
            segurador.liberar.set()
        primeira.join(_ESPERA)
        segunda.join(_ESPERA)

        assert erros_da_primeira == []
        assert [type(e) for e in erros_da_segunda] == [recusa]
        assert _donos(com_dois_donos) == {_DONOS[1]}

    def test_controle_sem_a_fila_o_restaurante_fica_sem_dono(self, com_dois_donos: Engine) -> None:
        segurador = _QueSeguramSemFila(com_dois_donos)
        primeira, erros = _em_thread(
            lambda: _situacao(com_dois_donos, segurador).execute(_desativar(_DONOS[0]))
        )

        primeira.start()
        try:
            assert segurador.gravou.wait(_ESPERA)
            _situacao(com_dois_donos, _SemFila(com_dois_donos)).execute(_desativar(_DONOS[1]))
        finally:
            segurador.liberar.set()
        primeira.join(_ESPERA)

        assert erros == []
        assert _donos(com_dois_donos) == set()

    def test_falha_depois_de_gravar_desfaz_a_situacao_e_a_revogacao(
        self, com_dois_donos: Engine
    ) -> None:
        with pytest.raises(_FalhaInjetada):
            _situacao(com_dois_donos, _QueFalhamDepoisDeGravar(com_dois_donos)).execute(
                _desativar(_DONOS[0])
            )

        sessao = PostgresSessionRepository(com_dois_donos).find_by_fingerprint(f"fp::{_DONOS[0]}")
        assert _donos(com_dois_donos) == set(_DONOS)
        assert sessao is not None
        assert sessao.revoked_at is None


def test_a_fila_nao_trava_quem_grava_pela_fk_do_restaurante(com_dois_donos: Engine) -> None:
    """`FOR NO KEY UPDATE`: com `FOR UPDATE`, o cadastro abaixo esperaria a edição."""
    segurador = _QueSeguramAUnidade(com_dois_donos)
    edicao, erros = _em_thread(
        lambda: _editar(com_dois_donos, segurador).execute(_rebaixar(_DONOS[0]))
    )
    cadastro, erros_do_cadastro = _em_thread(
        lambda: PostgresUnitRepository(com_dois_donos).add(
            Unit(id=UnitId("unit-a2"), restaurant_id=_REST, name="Praia")
        )
    )

    edicao.start()
    try:
        assert segurador.gravou.wait(_ESPERA)
        cadastro.start()
        cadastro.join(_ESPERA / 2)
        terminou_com_a_edicao_aberta = not cadastro.is_alive()
    finally:
        segurador.liberar.set()
    edicao.join(_ESPERA)
    cadastro.join(_ESPERA)

    assert terminou_com_a_edicao_aberta
    assert erros == erros_do_cadastro == []


def test_falha_depois_da_ultima_escrita_desfaz_papel_vinculos_e_revogacao(
    com_dois_donos: Engine,
) -> None:
    """Papel mudado com sessão viva, ou o contrário, não existe: é uma unidade só."""
    users = PostgresUserRepository(com_dois_donos)

    with pytest.raises(_FalhaInjetada):
        _editar(com_dois_donos, _QueFalhamDepoisDeGravar(com_dois_donos)).execute(
            _rebaixar(_DONOS[0])
        )

    sessao = PostgresSessionRepository(com_dois_donos).find_by_fingerprint(f"fp::{_DONOS[0]}")
    assert _donos(com_dois_donos) == set(_DONOS)
    assert users.list_memberships(_DONOS[0]) == ()
    assert sessao is not None
    assert sessao.revoked_at is None


def test_edicao_gravada_revoga_so_as_sessoes_da_conta(com_dois_donos: Engine) -> None:
    _editar(com_dois_donos).execute(_rebaixar(_DONOS[0]))

    sessoes = PostgresSessionRepository(com_dois_donos)
    revogadas = {
        dono: (s := sessoes.find_by_fingerprint(f"fp::{dono}")) is not None
        and s.revoked_at is not None
        for dono in _DONOS
    }
    assert revogadas == {_DONOS[0]: True, _DONOS[1]: False}
