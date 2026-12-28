"""Desativar e reativar conta, sobre o autorizador de produção (issue #259, ADR 0.0.0036).

O mundo é o de `test_user_accounts.py`: dois restaurantes em memória. O que a conta desativada
deixa de poder fazer está na suíte de cada use case que a recusa (login, renovação, senha,
`authorize_action`); aqui, quem muda a situação de quem e o que acontece com as sessões.
Recusa é medida também pelo estado: nada muda.
"""

import logging
from collections.abc import Callable
from datetime import timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    ChangeAccountStatusCommand,
    ListUsersCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import SessionId, SetupTokenId
from restaurant_hub.features.identity.application.dtos.session import Session
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    LastOwnerError,
    OwnAccessChangeError,
    PermissionDeniedError,
    TenantScopeRequiredError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
    UserNotVisibleError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.change_account_status import (
    ChangeAccountStatusUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import UserId
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.stub_action_authorizers import RecordingActionAuthorizer
from tests.fakes.shared.fake_clock import FakeClock
from tests.unit.features.identity.application.test_user_accounts import (
    _A,
    _ADMIN,
    _AGORA,
    _CONTAS,
    _U1,
    _Mundo,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def mundo() -> _Mundo:
    return _Mundo()


def _use_case(mundo: _Mundo, autorizador: object = None) -> ChangeAccountStatusUseCase:
    return ChangeAccountStatusUseCase(
        users=mundo.users,
        sessions=mundo.sessions,
        tokens=mundo.tokens,
        clock=FakeClock(_AGORA),
        unit_of_work=InMemoryUnitOfWork(mundo.users, mundo.sessions, mundo.tokens),
        authorizer=autorizador  # type: ignore[arg-type]
        or AuthorizeActionUseCase(users=mundo.users, units=mundo.units),
    )


def _command(ator: str, alvo: str, *, active: bool) -> ChangeAccountStatusCommand:
    """O command como a rota o monta: o tenant é o do ator (ou o do acesso do admin)."""
    como_dono = ator == _ADMIN
    return ChangeAccountStatusCommand(
        actor_id=UserId(ator),
        tenant_id=_A if como_dono else _CONTAS[ator][1],
        user_id=UserId(alvo),
        active=active,
        acting_tenant_id=_A if como_dono else None,
    )


def _desativar(mundo: _Mundo, alvo: str, ator: str = "dono") -> str:
    return _use_case(mundo).execute(_command(ator, alvo, active=False)).status.value


def _reativar(mundo: _Mundo, alvo: str, ator: str = "dono") -> str:
    return _use_case(mundo).execute(_command(ator, alvo, active=True)).status.value


def _ja_desativada(mundo: _Mundo, alvo: str) -> None:
    """Grava a situação sem passar pelo use case (nem pelas regras dele)."""
    mundo.users.update_active(mundo.users.users[UserId(alvo)].deactivate())


def _recusa(mundo: _Mundo, command: ChangeAccountStatusCommand, erro: type[Exception]) -> None:
    antes = mundo.estado()

    with pytest.raises(erro) as capturado:
        _use_case(mundo).execute(command)

    assert type(capturado.value) is erro
    assert mundo.estado() == antes


# ---------------------------------------------------------------------------
# Quem pode, e o que muda
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ator", "alvo"),
    [
        ("dono", "gerente-1"),
        ("dono", "rh-1"),
        ("dono", "func-1-2"),
        ("dono", "sem-unidade"),
        ("dono", "dono-convidado"),
        ("rh-1", "gerente-1"),
        ("rh-1", "func-1"),
        (_ADMIN, "gerente-1"),
    ],
)
def test_quem_pode_desativa_e_reativa_e_so_a_situacao_e_as_sessoes_mudam(
    mundo: _Mundo, ator: str, alvo: str
) -> None:
    papel, _, unidades = _CONTAS[alvo]
    antes = _use_case(mundo).execute(_command(ator, alvo, active=True))

    desativada = _use_case(mundo).execute(_command(ator, alvo, active=False))

    assert (desativada.id, desativada.role) == (UserId(alvo), papel)
    assert desativada.status.value == "disabled"
    assert set(desativada.unit_ids) == set(unidades)
    assert {u.id for u in mundo.users.users.values() if not u.is_active} == {alvo}
    assert {c for c in _CONTAS if not mundo.sessao_viva(c)} == {alvo}

    # A reativação devolve o que a conta era — inclusive "pendente", para a convidada.
    assert _use_case(mundo).execute(_command(ator, alvo, active=True)) == antes
    assert mundo.users.users[UserId(alvo)].is_active


def test_a_listagem_passa_a_dizer_desativada(mundo: _Mundo) -> None:
    """Também a convidada: enquanto desativada, o convite dela não serve."""
    _desativar(mundo, "gerente-1")
    _desativar(mundo, "func-1")

    results = mundo.listar.execute(ListUsersCommand(actor_id=UserId("dono"), tenant_id=_A))

    assert {r.id for r in results if r.status.value == "disabled"} == {"gerente-1", "func-1"}


def test_reativar_revoga_a_sessao_que_um_login_simultaneo_gravou(mundo: _Mundo) -> None:
    """O login conferiu a conta antes da desativação e gravou a sessão depois dela. Morta
    enquanto a conta está desativada, ela não pode ressuscitar com a reativação."""
    _desativar(mundo, "func-1")
    mundo.sessions.add(
        Session(
            id=SessionId("sess-da-corrida"),
            user_id=UserId("func-1"),
            refresh_token_fingerprint="fp::corrida",
            issued_at=_AGORA,
            expires_at=_AGORA + timedelta(days=14),
        )
    )

    _reativar(mundo, "func-1")

    sessao = mundo.sessions.find_by_fingerprint("fp::corrida")
    assert sessao is not None
    assert sessao.revoked_at is not None


# ---------------------------------------------------------------------------
# Quem não pode
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("active", [False, True], ids=["desativar", "reativar"])
@pytest.mark.parametrize(
    ("ator", "alvo", "erro"),
    [
        pytest.param("gerente-1", "func-1", PermissionDeniedError, id="gerente"),
        pytest.param("func-1", "func-1-2", PermissionDeniedError, id="funcionario"),
        pytest.param("rh-1", "dono-convidado", UnitScopeRequiredError, id="rh-x-dono"),
        pytest.param("rh-1", "dono-na-1", PermissionDeniedError, id="rh-x-dono-com-unidade"),
        pytest.param("rh-1", "rh-na-1", PermissionDeniedError, id="rh-x-outro-rh"),
        pytest.param("rh-1", "func-2", UnitNotVisibleError, id="rh-x-outra-unidade"),
        pytest.param("rh-1", "func-1-2", UnitNotVisibleError, id="rh-x-unidade-a-mais"),
        pytest.param("rh-1", "sem-unidade", UnitScopeRequiredError, id="rh-x-sem-unidade"),
    ],
)
def test_ninguem_muda_a_situacao_de_quem_nao_alcanca(
    mundo: _Mundo, ator: str, alvo: str, erro: type[Exception], active: bool
) -> None:
    # Um dono e um RH vinculados à unidade 1: o que sobra para recusá-los é só o papel.
    if alvo.endswith("-na-1"):
        base = "dono-convidado" if alvo.startswith("dono") else "rh-1"
        origem = "func-1-2"
        conta = mundo.users.users[UserId(origem)].change_role(mundo.users.users[UserId(base)].role)
        mundo.users.update_access(conta, [conta.link_to_unit(mundo.units.units[_U1])])
        alvo = origem
    if active:
        _ja_desativada(mundo, alvo)

    _recusa(mundo, _command(ator, alvo, active=active), erro)


@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("ator", ["dono", "rh-1", _ADMIN])
def test_ninguem_muda_a_situacao_da_propria_conta(mundo: _Mundo, ator: str, active: bool) -> None:
    _recusa(mundo, _command(ator, ator, active=active), OwnAccessChangeError)


@pytest.mark.parametrize("ator", ["dono", "rh-1", _ADMIN])
def test_conta_de_outro_restaurante_e_inexistente_sao_a_mesma_recusa(
    mundo: _Mundo, ator: str
) -> None:
    for alvo in ("dono-b", "gerente-b", "fantasma"):
        for active in (False, True):
            _recusa(mundo, _command(ator, alvo, active=active), UserNotVisibleError)


def test_quem_foi_desativado_nao_desativa_ninguem(mundo: _Mundo) -> None:
    _desativar(mundo, "rh-1")

    _recusa(mundo, _command("rh-1", "func-1", active=False), InvalidAccessTokenError)


def test_sem_restaurante_e_recusado_mesmo_com_autorizador_permissivo(mundo: _Mundo) -> None:
    command = ChangeAccountStatusCommand(
        actor_id=_ADMIN, tenant_id=None, user_id=UserId("func-1"), active=False
    )

    with pytest.raises(TenantScopeRequiredError):
        _use_case(mundo, RecordingActionAuthorizer()).execute(command)


# ---------------------------------------------------------------------------
# O último dono
# ---------------------------------------------------------------------------


def test_o_unico_dono_que_consegue_entrar_nao_e_desativado(mundo: _Mundo) -> None:
    """O outro dono é só convidado: ninguém entra com uma conta sem senha."""
    _recusa(mundo, _command(_ADMIN, "dono", active=False), LastOwnerError)


def test_com_outro_dono_ativo_passa_e_o_que_sobra_fica_protegido(mundo: _Mundo) -> None:
    mundo.tokens.consume(SetupTokenId("convite-dono-convidado"), _AGORA)

    assert _desativar(mundo, "dono", _ADMIN) == "disabled"

    # Agora o outro dono é o último: o desativado não conta.
    _recusa(mundo, _command(_ADMIN, "dono-convidado", active=False), LastOwnerError)
    # E reativar nunca esbarra na regra.
    assert _reativar(mundo, "dono", _ADMIN) == "active"


# ---------------------------------------------------------------------------
# Repetição, ordem e auditoria
# ---------------------------------------------------------------------------


def test_pedir_a_situacao_que_a_conta_ja_tem_nao_faz_nada(
    mundo: _Mundo, caplog: pytest.LogCaptureFixture
) -> None:
    antes = mundo.estado()
    with caplog.at_level(logging.INFO):
        assert _reativar(mundo, "gerente-1") == "active"
    assert mundo.estado() == antes  # a sessão da conta ativa continua viva

    _desativar(mundo, "gerente-1")
    antes = mundo.estado()
    caplog.clear()
    with caplog.at_level(logging.INFO):
        assert _desativar(mundo, "gerente-1") == "disabled"

    assert mundo.estado() == antes
    assert caplog.records == []


def test_a_ordem_dentro_da_unidade(mundo: _Mundo, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fila antes de toda leitura e as sessões antes da conta, como em `UpdateUserAccess`."""
    ordem: list[str] = []

    def anotar(repositorio: object, nome: str) -> None:
        original: Callable[..., object] = getattr(repositorio, nome)

        def anotando(*args: object) -> object:
            ordem.append(nome)
            return original(*args)

        monkeypatch.setattr(repositorio, nome, anotando)

    for metodo in (
        "lock_access_changes",
        "find_by_id",
        "list_memberships",
        "list_by_tenant",
        "update_active",
    ):
        anotar(mundo.users, metodo)
    anotar(mundo.sessions, "revoke_all_for_user")

    _use_case(mundo, RecordingActionAuthorizer()).execute(
        _command("dono", "dono-convidado", active=False)
    )

    assert ordem == [
        "lock_access_changes",
        "find_by_id",
        "list_memberships",
        "list_by_tenant",
        "revoke_all_for_user",
        "update_active",
    ]


def test_cada_mudanca_gravada_deixa_uma_linha_de_log_sem_email(
    mundo: _Mundo, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        _desativar(mundo, "gerente-1", "rh-1")
        _reativar(mundo, "gerente-1")
        with pytest.raises(OwnAccessChangeError):
            _desativar(mundo, "dono")

    assert [r.getMessage() for r in caplog.records] == [
        "conta desativada: ator=rh-1 conta=gerente-1 restaurante=rest-a",
        "conta reativada: ator=dono conta=gerente-1 restaurante=rest-a",
    ]
