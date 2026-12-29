"""Listar as contas e editar o acesso de uma, sobre o autorizador de produção (issue #328).

ADR 0.0.0035. `test_use_cases_authorize.py` prova a forma (o que se pede ao autorizador);
aqui se prova o resultado, com dois restaurantes em memória: quem vê quem, quem edita quem,
e o que acontece com as sessões. Recusa é medida também pelo estado: nada muda.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    ListUsersCommand,
    UpdateUserAccessCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SessionId,
    SetupTokenId,
)
from restaurant_hub.features.identity.application.dtos.results import UserSummaryResult
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    LastOwnerError,
    OwnAccessChangeError,
    PermissionDeniedError,
    TenantNotVisibleError,
    TenantScopeRequiredError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
    UserNotVisibleError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.list_users import ListUsersUseCase
from restaurant_hub.features.identity.application.use_cases.update_user_access import (
    UpdateUserAccessUseCase,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.in_memory_password_setup_token_repository import (
    InMemoryPasswordSetupTokenRepository,
)
from tests.fakes.features.identity.in_memory_session_repository import (
    InMemorySessionRepository,
)
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository
from tests.fakes.features.identity.stub_action_authorizers import RecordingActionAuthorizer
from tests.fakes.shared.fake_clock import FakeClock

pytestmark = pytest.mark.unit

_AGORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
_A = RestaurantId("rest-a")
_B = RestaurantId("rest-b")
_U1, _U2, _UB = UnitId("u1"), UnitId("u2"), UnitId("ub")
_ADMIN = UserId("admin")

# Restaurante A: dois donos (um só convidado) e a equipe das unidades 1 e 2.
_CONTAS: dict[str, tuple[Role, RestaurantId, tuple[UnitId, ...]]] = {
    "dono": (Role.OWNER, _A, ()),
    "dono-convidado": (Role.OWNER, _A, ()),
    "gerente-1": (Role.MANAGER, _A, (_U1,)),
    "outro-gerente-1": (Role.MANAGER, _A, (_U1,)),
    "rh-1": (Role.HR, _A, (_U1,)),
    "func-1": (Role.EMPLOYEE, _A, (_U1,)),
    "func-2": (Role.EMPLOYEE, _A, (_U2,)),
    "func-1-2": (Role.EMPLOYEE, _A, (_U2, _U1)),
    "sem-unidade": (Role.EMPLOYEE, _A, ()),
    "dono-b": (Role.OWNER, _B, ()),
    "gerente-b": (Role.MANAGER, _B, (_UB,)),
}
_PENDENTES = ("dono-convidado", "func-1")


class _Mundo:
    """Dois restaurantes em memória e os dois use cases, com o autorizador de verdade."""

    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.units = InMemoryUnitRepository()
        self.sessions = InMemorySessionRepository()
        self.tokens = InMemoryPasswordSetupTokenRepository()
        for unidade, tenant in ((_U1, _A), (_U2, _A), (_UB, _B)):
            self.units.add(Unit(id=unidade, restaurant_id=tenant, name=f"Unidade {unidade}"))
        self.users.add(
            User(id=_ADMIN, email=Email("adm@x.com"), role=Role.PLATFORM_ADMIN, tenant_id=None),
            PasswordHash("h"),
        )
        for conta, (papel, tenant, unidades) in _CONTAS.items():
            user = User(
                id=UserId(conta), email=Email(f"{conta}@x.com"), role=papel, tenant_id=tenant
            )
            self.users.add(
                user, PasswordHash("h"), [user.link_to_unit(self.units.units[u]) for u in unidades]
            )
            self.sessions.add(
                Session(
                    id=SessionId(f"sess-{conta}"),
                    user_id=UserId(conta),
                    refresh_token_fingerprint=f"fp::{conta}",
                    issued_at=_AGORA,
                    expires_at=_AGORA + timedelta(days=14),
                )
            )
        for conta in _PENDENTES:
            self.tokens.add(
                PasswordSetupToken(
                    id=SetupTokenId(f"convite-{conta}"),
                    user_id=UserId(conta),
                    purpose=SetupTokenPurpose.INVITATION,
                    token_fingerprint=f"tfp::{conta}",
                    issued_at=_AGORA - timedelta(days=30),
                    # Vencido de propósito: convite vencido continua pendente.
                    expires_at=_AGORA - timedelta(days=27),
                )
            )
        autorizador = AuthorizeActionUseCase(users=self.users, units=self.units)
        self.listar = ListUsersUseCase(self.users, self.tokens, autorizador)
        self.editar = self.edicao_com(autorizador)

    def edicao_com(self, autorizador: object) -> UpdateUserAccessUseCase:
        return UpdateUserAccessUseCase(
            users=self.users,
            units=self.units,
            sessions=self.sessions,
            tokens=self.tokens,
            clock=FakeClock(_AGORA),
            unit_of_work=InMemoryUnitOfWork(self.users, self.sessions, self.tokens),
            authorizer=autorizador,  # type: ignore[arg-type]
        )

    def estado(self) -> object:
        """Papel, situação, vínculos e sessões de todas as contas."""
        return (
            {u.id: (u.role, u.is_active) for u in self.users.users.values()},
            sorted((m.user_id, m.unit_id) for m in self.users.memberships),
            {conta: self.sessao_viva(conta) for conta in _CONTAS},
        )

    def sessao_viva(self, conta: str) -> bool:
        sessao = self.sessions.find_by_fingerprint(f"fp::{conta}")
        assert sessao is not None
        return sessao.revoked_at is None


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


def _command(
    ator: str,
    alvo: str,
    role: Role | None = None,
    unit_ids: tuple[UnitId, ...] | None = None,
) -> UpdateUserAccessCommand:
    """O command como a rota o monta: o tenant é o do ator (ou o do acesso do admin)."""
    como_dono = ator == _ADMIN
    return UpdateUserAccessCommand(
        actor_id=UserId(ator),
        tenant_id=_A if como_dono else _CONTAS[ator][1],
        user_id=UserId(alvo),
        role=role,
        unit_ids=unit_ids,
        acting_tenant_id=_A if como_dono else None,
    )


def _recusa(mundo: _Mundo, command: UpdateUserAccessCommand, erro: type[Exception]) -> None:
    antes = mundo.estado()

    with pytest.raises(erro) as capturado:
        mundo.editar.execute(command)

    assert type(capturado.value) is erro
    assert mundo.estado() == antes


# ---------------------------------------------------------------------------
# Listagem
# ---------------------------------------------------------------------------


def _visto_por(mundo: _Mundo, ator: str) -> list[str]:
    results = mundo.listar.execute(
        ListUsersCommand(actor_id=UserId(ator), tenant_id=_CONTAS[ator][1])
    )
    return [r.id for r in results]


_DA_UNIDADE_1 = ["func-1", "func-1-2", "gerente-1", "outro-gerente-1", "rh-1"]


@pytest.mark.parametrize(
    ("ator", "esperado"),
    [
        ("dono", sorted(c for c, (_, tenant, _u) in _CONTAS.items() if tenant == _A)),
        ("gerente-1", _DA_UNIDADE_1),
        ("rh-1", _DA_UNIDADE_1),
        ("dono-b", ["dono-b", "gerente-b"]),
        ("gerente-b", ["gerente-b"]),
    ],
)
def test_cada_um_ve_as_contas_que_alcanca_em_ordem_de_email(
    mundo: _Mundo, ator: str, esperado: list[str]
) -> None:
    visto = _visto_por(mundo, ator)

    assert sorted(visto) == sorted(esperado)
    assert visto == sorted(visto, key=lambda conta: f"{conta}@x.com")


def test_funcionario_nao_lista(mundo: _Mundo) -> None:
    with pytest.raises(PermissionDeniedError):
        _visto_por(mundo, "func-1")


def test_a_conta_listada_traz_papel_situacao_e_todas_as_unidades(mundo: _Mundo) -> None:
    """O gerente da 1 vê a conta das duas unidades inteira: omitir a 2 faria a tela
    mandar de volta uma lista incompleta, e a edição derrubaria o vínculo."""
    results = mundo.listar.execute(ListUsersCommand(actor_id=UserId("gerente-1"), tenant_id=_A))
    por_id = {r.id: r for r in results}

    assert por_id[UserId("func-1-2")] == UserSummaryResult(
        id=UserId("func-1-2"),
        email=Email("func-1-2@x.com"),
        role=Role.EMPLOYEE,
        tenant_id=_A,
        unit_ids=(_U1, _U2),
        status="active",  # type: ignore[arg-type]
    )
    assert {c: r.status.value for c, r in por_id.items()} == {
        "func-1": "pending",
        "func-1-2": "active",
        "gerente-1": "active",
        "outro-gerente-1": "active",
        "rh-1": "active",
    }


def test_o_admin_como_dono_lista_o_restaurante_do_acesso_e_so_ele(mundo: _Mundo) -> None:
    """ADR 0.0.0029 — e ele mesmo não aparece: não é conta do restaurante."""
    como_dono = mundo.listar.execute(
        ListUsersCommand(actor_id=_ADMIN, tenant_id=_A, acting_tenant_id=_A)
    )

    assert [r.id for r in como_dono] == _visto_por(mundo, "dono")
    with pytest.raises(PermissionDeniedError):
        mundo.listar.execute(ListUsersCommand(actor_id=_ADMIN, tenant_id=None))


def test_listar_o_restaurante_alheio_e_recusado(mundo: _Mundo) -> None:
    with pytest.raises(TenantNotVisibleError):
        mundo.listar.execute(ListUsersCommand(actor_id=UserId("dono"), tenant_id=_B))


def test_a_listagem_nao_confia_so_no_autorizador(mundo: _Mundo) -> None:
    """Sem ator gravado ou sem restaurante, recusa mesmo com um autorizador que concede."""
    listar = ListUsersUseCase(mundo.users, mundo.tokens, RecordingActionAuthorizer())

    with pytest.raises(InvalidAccessTokenError):
        listar.execute(ListUsersCommand(actor_id=UserId("fantasma"), tenant_id=_A))
    with pytest.raises(TenantScopeRequiredError):
        listar.execute(ListUsersCommand(actor_id=UserId("dono"), tenant_id=None))


def test_a_listagem_sobrevive_a_um_repositorio_que_devolve_conta_alheia(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O isolamento é também da entidade, não só do `WHERE` do adapter."""
    monkeypatch.setattr(
        mundo.users, "list_by_tenant", lambda _tenant: tuple(mundo.users.users.values())
    )

    assert not {"dono-b", "gerente-b", "admin"} & set(_visto_por(mundo, "dono"))


# ---------------------------------------------------------------------------
# Edição — o que passa
# ---------------------------------------------------------------------------


def test_editar_grava_e_devolve_a_conta_como_ficou(mundo: _Mundo) -> None:
    result = mundo.editar.execute(_command("dono", "func-1", Role.HR, (_U2, _U1, _U2)))

    assert (result.role, result.unit_ids, result.status.value) == (Role.HR, (_U1, _U2), "pending")
    gravada = mundo.users.users[UserId("func-1")]
    assert (gravada.role, gravada.email.value) == (Role.HR, "func-1@x.com")
    assert {m.unit_id for m in mundo.users.list_memberships(UserId("func-1"))} == {_U1, _U2}


def test_o_campo_omitido_fica_como_estava(mundo: _Mundo) -> None:
    so_papel = mundo.editar.execute(_command("dono", "func-1-2", Role.HR))
    so_unidades = mundo.editar.execute(_command("dono", "func-1-2", None, ()))

    assert (so_papel.role, so_papel.unit_ids) == (Role.HR, (_U1, _U2))
    assert (so_unidades.role, so_unidades.unit_ids) == (Role.HR, ())


@pytest.mark.parametrize(
    ("ator", "alvo", "role", "unit_ids"),
    [
        pytest.param("gerente-1", "func-1", Role.HR, None, id="gerente-promove-a-rh"),
        pytest.param("gerente-1", "outro-gerente-1", Role.EMPLOYEE, None, id="gerente-x-gerente"),
        # Issue #269: o RH cria gerente, então também o edita e promove.
        pytest.param("rh-1", "func-1", Role.MANAGER, None, id="rh-promove-a-gerente"),
        pytest.param("dono", "func-1", Role.OWNER, None, id="dono-faz-outro-dono"),
        pytest.param("dono", "sem-unidade", None, (_U1,), id="dono-vincula-quem-nao-tem-unidade"),
        pytest.param("dono", "dono-convidado", Role.MANAGER, (_U1,), id="dono-rebaixa-dono"),
        pytest.param(_ADMIN, "gerente-1", Role.OWNER, None, id="admin-como-dono"),
    ],
)
def test_quem_poderia_criar_as_duas_contas_edita(
    mundo: _Mundo, ator: str, alvo: str, role: Role | None, unit_ids: tuple[UnitId, ...] | None
) -> None:
    result = mundo.editar.execute(_command(ator, alvo, role, unit_ids))

    papel_antes, _, unidades_antes = _CONTAS[alvo]
    assert result.role is (role if role is not None else papel_antes)
    assert result.unit_ids == (unit_ids if unit_ids is not None else unidades_antes)


# ---------------------------------------------------------------------------
# Edição — o que não passa
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ator", "alvo", "role", "unit_ids", "erro"),
    [
        # Conceder o que não se detém: a conta como **ficaria**.
        pytest.param(
            "gerente-1", "func-1", Role.OWNER, None, PermissionDeniedError, id="gerente-faz-dono"
        ),
        pytest.param("rh-1", "func-1", Role.OWNER, None, PermissionDeniedError, id="rh-faz-dono"),
        pytest.param(
            "dono", "func-1", Role.PLATFORM_ADMIN, None, PermissionDeniedError, id="dono-faz-admin"
        ),
        pytest.param(
            _ADMIN,
            "func-1",
            Role.PLATFORM_ADMIN,
            None,
            PermissionDeniedError,
            id="admin-como-dono-faz-admin",
        ),
        pytest.param(
            "gerente-1", "func-1", None, (_U1, _U2), UnitNotVisibleError, id="unidade-que-nao-e-sua"
        ),
        pytest.param(
            "gerente-1", "func-1", None, (), UnitScopeRequiredError, id="gerente-tira-as-unidades"
        ),
        # Mexer em quem não se poderia criar: a conta como **está**.
        # O dono não tem unidade: a primeira permissão por unidade conferida já recusa.
        pytest.param(
            "gerente-1", "dono", Role.EMPLOYEE, (_U1,), UnitScopeRequiredError, id="rebaixa-o-dono"
        ),
        pytest.param(
            "gerente-1", "func-2", None, (_U1,), UnitNotVisibleError, id="puxa-de-outra-unidade"
        ),
        pytest.param(
            "gerente-1", "func-1-2", None, (_U1,), UnitNotVisibleError, id="tira-da-outra-unidade"
        ),
        pytest.param(
            "gerente-1", "sem-unidade", None, (_U1,), UnitScopeRequiredError, id="adota-sem-unidade"
        ),
        pytest.param(
            "func-1", "func-1-2", Role.OWNER, None, PermissionDeniedError, id="funcionario"
        ),
        # Outro restaurante.
        pytest.param(
            "dono", "func-1", None, (_UB,), TenantNotVisibleError, id="unidade-de-outro-restaurante"
        ),
    ],
)
def test_ninguem_concede_nem_retira_acesso_que_nao_poderia_criar(  # noqa: PLR0913
    mundo: _Mundo,
    ator: str,
    alvo: str,
    role: Role | None,
    unit_ids: tuple[UnitId, ...] | None,
    erro: type[Exception],
) -> None:
    _recusa(mundo, _command(ator, alvo, role, unit_ids), erro)


@pytest.mark.parametrize("ator", ["dono", "gerente-1", "rh-1", _ADMIN])
@pytest.mark.parametrize("role", [Role.EMPLOYEE, Role.OWNER, None])
def test_ninguem_edita_o_proprio_acesso(mundo: _Mundo, ator: str, role: Role | None) -> None:
    """Nem para menos, nem para o mesmo papel, nem só as unidades."""
    _recusa(mundo, _command(ator, ator, role, (_U1,)), OwnAccessChangeError)


@pytest.mark.parametrize("ator", ["dono", "gerente-1", _ADMIN])
def test_conta_de_outro_restaurante_e_inexistente_sao_a_mesma_recusa(
    mundo: _Mundo, ator: str
) -> None:
    for alvo in ("dono-b", "gerente-b", "fantasma"):
        _recusa(mundo, _command(ator, alvo, Role.EMPLOYEE, (_U1,)), UserNotVisibleError)


def test_edicao_sem_restaurante_e_recusada_mesmo_com_autorizador_permissivo(mundo: _Mundo) -> None:
    editar = mundo.edicao_com(RecordingActionAuthorizer())
    command = UpdateUserAccessCommand(
        actor_id=_ADMIN, tenant_id=None, user_id=UserId("func-1"), role=Role.OWNER
    )

    with pytest.raises(TenantScopeRequiredError):
        editar.execute(command)


def test_unidade_inexistente_responde_como_a_alheia(mundo: _Mundo) -> None:
    """Como na criação: nem o dono distingue a unidade que não existe da que não vê."""
    _recusa(
        mundo,
        _command("dono", "func-1", Role.HR, (UnitId("nao-existe"),)),
        UnitNotVisibleError,
    )


# ---------------------------------------------------------------------------
# O último dono
# ---------------------------------------------------------------------------


def test_o_unico_dono_com_conta_ativa_nao_e_rebaixado(mundo: _Mundo) -> None:
    """Só o admin chega aqui: um dono é sempre outro dono. O convidado não conta: ninguém
    entra com uma conta sem senha."""
    _recusa(mundo, _command(_ADMIN, "dono", Role.MANAGER, (_U1,)), LastOwnerError)


def test_com_outro_dono_ativo_o_admin_rebaixa(mundo: _Mundo) -> None:
    mundo.tokens.consume(SetupTokenId("convite-dono-convidado"), _AGORA)

    result = mundo.editar.execute(_command(_ADMIN, "dono", Role.MANAGER, (_U1,)))

    assert result.role is Role.MANAGER


def test_dono_de_outro_restaurante_nao_conta(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`dono-b` é dono ativo, do restaurante B: o que protege é a lista ser do tenant."""
    vistos: list[RestaurantId] = []
    original = mundo.users.list_by_tenant

    def anotando(tenant_id: RestaurantId) -> tuple[User, ...]:
        vistos.append(tenant_id)
        return original(tenant_id)

    monkeypatch.setattr(mundo.users, "list_by_tenant", anotando)

    _recusa(mundo, _command(_ADMIN, "dono", Role.HR, (_U1,)), LastOwnerError)
    assert vistos == [_A]


def test_dono_desativado_nao_conta_como_o_outro_dono(mundo: _Mundo) -> None:
    """Issue #259 — ele tem senha, mas não entra."""
    mundo.tokens.consume(SetupTokenId("convite-dono-convidado"), _AGORA)
    outro = mundo.users.users[UserId("dono-convidado")]
    mundo.users.update_active(outro.deactivate())

    _recusa(mundo, _command(_ADMIN, "dono", Role.MANAGER, (_U1,)), LastOwnerError)


def test_editar_a_conta_desativada_nao_a_reativa(mundo: _Mundo) -> None:
    """Issue #259 — e a situação lida é `disabled`, mesmo com convite em aberto."""
    mundo.users.update_active(mundo.users.users[UserId("func-1")].deactivate())

    result = mundo.editar.execute(_command("dono", "func-1", Role.HR))

    assert (result.role, result.status.value) == (Role.HR, "disabled")
    assert not mundo.users.users[UserId("func-1")].is_active


def test_mudar_so_as_unidades_do_unico_dono_passa(mundo: _Mundo) -> None:
    result = mundo.editar.execute(_command(_ADMIN, "dono", None, (_U1,)))

    assert (result.role, result.unit_ids) == (Role.OWNER, (_U1,))


# ---------------------------------------------------------------------------
# Sessões, ordem e auditoria
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("alvo", "role", "unit_ids", "cai"),
    [
        pytest.param("rh-1", Role.EMPLOYEE, None, True, id="papel-menor"),
        pytest.param("func-1-2", None, (_U1,), True, id="unidade-a-menos"),
        pytest.param("func-1", None, (_U2,), True, id="unidade-trocada"),
        pytest.param("func-1", Role.HR, None, False, id="papel-maior"),
        pytest.param("func-1", None, (_U1, _U2), False, id="unidade-a-mais"),
        pytest.param("func-1", Role.EMPLOYEE, (_U1,), False, id="igual"),
    ],
)
def test_as_sessoes_caem_quando_o_acesso_diminui_e_so_as_da_conta(
    mundo: _Mundo, alvo: str, role: Role | None, unit_ids: tuple[UnitId, ...] | None, cai: bool
) -> None:
    mundo.editar.execute(_command("dono", alvo, role, unit_ids))

    assert {conta for conta in _CONTAS if not mundo.sessao_viva(conta)} == (
        {alvo} if cai else set()
    )


def test_a_ordem_dentro_da_unidade(mundo: _Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fila antes de toda leitura: o que se lê antes dela pode ter mudado quando ela é
    concedida (a corrida está em `test_update_user_access_concorrente.py`). E as sessões
    antes da conta, a ordem de `SetPasswordWithTokenUseCase`: na inversa, os dois sobre a
    mesma conta se travariam mutuamente."""
    ordem: list[str] = []

    def anotar(repositorio: object, nome: str) -> None:
        original: Callable[..., object] = getattr(repositorio, nome)

        def anotando(*args: object) -> object:
            ordem.append(nome)
            return original(*args)

        monkeypatch.setattr(repositorio, nome, anotando)

    for metodo in ("lock_access_changes", "list_memberships", "list_by_tenant", "update_access"):
        anotar(mundo.users, metodo)
    anotar(mundo.sessions, "revoke_all_for_user")

    mundo.edicao_com(RecordingActionAuthorizer()).execute(
        _command("dono", "dono-convidado", Role.HR, (_U1,))
    )

    assert ordem == [
        "lock_access_changes",
        "list_memberships",
        "list_by_tenant",
        "revoke_all_for_user",
        "update_access",
    ]


def test_a_mudanca_gravada_deixa_uma_linha_de_log_sem_email(
    mundo: _Mundo, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        mundo.editar.execute(_command("dono", "gerente-1", Role.EMPLOYEE))
        with pytest.raises(OwnAccessChangeError):
            mundo.editar.execute(_command("dono", "dono", Role.EMPLOYEE))

    assert [r.getMessage() for r in caplog.records] == [
        "acesso editado: ator=dono conta=gerente-1 restaurante=rest-a "
        "papel=manager->employee unidades=1->1 sessoes_revogadas=True"
    ]
