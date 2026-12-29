"""Emitir outro link para uma conta pendente, com o autorizador de produção (issue #451).

ADR 0.0.0040. O mundo é o de `test_user_accounts.py`: `func-1` (unidade 1) e `dono-convidado` ainda
não definiram a senha, e o convite dos dois já venceu. Quem poderia criar a conta emite, o link
anterior morre, e a recusa não muda nenhum link.
"""

import logging
from datetime import timedelta

import pytest

from restaurant_hub.features.identity.application.dtos.commands import ReissueSetupLinkCommand
from restaurant_hub.features.identity.application.dtos.identifiers import SetupTokenId
from restaurant_hub.features.identity.application.dtos.setup_tokens import (
    PasswordSetupToken,
    SetupTokenPurpose,
)
from restaurant_hub.features.identity.application.errors import (
    AccountNotPendingError,
    PermissionDeniedError,
    TenantScopeRequiredError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
    UserNotVisibleError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.reissue_setup_link import (
    ReissueSetupLinkUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from tests.fakes.features.identity.fake_setup_token_issuer import FakeSetupTokenIssuer
from tests.fakes.features.identity.in_memory_unit_of_work import InMemoryUnitOfWork
from tests.fakes.features.identity.stub_action_authorizers import RecordingActionAuthorizer
from tests.fakes.shared.fake_clock import FakeClock
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.unit.features.identity.application.test_user_accounts import (
    _A,
    _ADMIN,
    _AGORA,
    _CONTAS,
    _U1,
    _U2,
    _Mundo,
)

pytestmark = pytest.mark.unit

_ENTREGA = timedelta(hours=168)


class _Balcao:
    def __init__(self) -> None:
        self.mundo = _Mundo()
        self.issuer = FakeSetupTokenIssuer()
        self.use_case = self.com(
            AuthorizeActionUseCase(users=self.mundo.users, units=self.mundo.units)
        )

    def com(self, autorizador: object) -> ReissueSetupLinkUseCase:
        return ReissueSetupLinkUseCase(
            users=self.mundo.users,
            tokens=self.mundo.tokens,
            token_issuer=self.issuer,
            id_generator=FakeIdGenerator(),
            clock=FakeClock(_AGORA),
            handover_ttl=_ENTREGA,
            base_url="https://app.exemplo.com",
            unit_of_work=InMemoryUnitOfWork(self.mundo.users, self.mundo.tokens),
            authorizer=autorizador,  # type: ignore[arg-type]
        )

    def abrir(self, conta: str, purpose: SetupTokenPurpose, nome: str) -> None:
        self.mundo.tokens.add(
            PasswordSetupToken(
                id=SetupTokenId(nome),
                user_id=UserId(conta),
                purpose=purpose,
                token_fingerprint=f"tfp::{nome}",
                issued_at=_AGORA,
                expires_at=_AGORA + timedelta(hours=1),
            )
        )

    def abertos(self, conta: str) -> dict[str, PasswordSetupToken]:
        return {
            t.token_fingerprint: t
            for t in self.mundo.tokens.tokens.values()
            if t.user_id == conta and t.consumed_at is None
        }

    def links(self) -> object:
        return {conta: set(self.abertos(conta)) for conta in _CONTAS}


@pytest.fixture
def balcao() -> _Balcao:
    return _Balcao()


def _command(
    ator: str, alvo: str = "func-1", tenant: RestaurantId | None = _A
) -> ReissueSetupLinkCommand:
    return ReissueSetupLinkCommand(
        actor_id=UserId(ator),
        tenant_id=tenant,
        user_id=UserId(alvo),
        acting_tenant_id=_A if ator == _ADMIN else None,
    )


@pytest.mark.parametrize(
    ("ator", "alvo"),
    [
        ("dono", "func-1"),
        ("dono", "dono-convidado"),
        ("gerente-1", "func-1"),
        ("rh-1", "func-1"),
        (_ADMIN, "func-1"),
    ],
)
def test_quem_poderia_criar_a_conta_recebe_o_link_novo_e_o_anterior_morre(
    balcao: _Balcao, ator: str, alvo: str
) -> None:
    # A redefinição que a própria pessoa pediu também é um link da mesma conta.
    balcao.abrir(alvo, SetupTokenPurpose.PASSWORD_RESET, "reset")

    result = balcao.use_case.execute(_command(ator, alvo))

    assert result.setup_link == "https://app.exemplo.com/definir-senha?token=setup-1"
    ((digital, novo),) = balcao.abertos(alvo).items()
    assert digital == balcao.issuer.fingerprint("setup-1")
    assert novo.purpose is SetupTokenPurpose.INVITATION
    assert novo.expires_at - novo.issued_at == _ENTREGA
    outra = {"func-1": "dono-convidado", "dono-convidado": "func-1"}[alvo]
    assert set(balcao.abertos(outra)) == {f"tfp::{outra}"}


def test_emitir_duas_vezes_deixa_so_o_ultimo(balcao: _Balcao) -> None:
    balcao.use_case.execute(_command("dono"))
    balcao.use_case.execute(_command("gerente-1"))

    assert set(balcao.abertos("func-1")) == {balcao.issuer.fingerprint("setup-2")}


@pytest.mark.parametrize(
    ("ator", "alvo", "tenant", "erro"),
    [
        # Sem `view_users`.
        ("func-2", "func-1", _A, PermissionDeniedError),
        # Quem não cria dono não emite o link de um.
        ("gerente-1", "dono-convidado", _A, UnitScopeRequiredError),
        ("rh-1", "dono-convidado", _A, UnitScopeRequiredError),
        # Outro restaurante, conta que não existe e ator sem restaurante.
        ("dono-b", "func-1", RestaurantId("rest-b"), UserNotVisibleError),
        ("dono", "ninguem", _A, UserNotVisibleError),
        ("admin-sem-acesso", "func-1", None, None),
        # O admin como dono não recebe a credencial de um dono (ADR 0.0.0040).
        (_ADMIN, "dono-convidado", _A, PermissionDeniedError),
        # Já definiu a senha.
        ("dono", "func-2", _A, AccountNotPendingError),
        ("dono", "dono", _A, AccountNotPendingError),
    ],
)
def test_recusa_nao_muda_nenhum_link(
    balcao: _Balcao, ator: str, alvo: str, tenant: RestaurantId | None, erro: type[Exception] | None
) -> None:
    antes = balcao.links()
    command = _command(ator, alvo, tenant)
    if erro is None:
        # Um autorizador que liberasse sem restaurante não basta.
        with pytest.raises(TenantScopeRequiredError):
            balcao.com(RecordingActionAuthorizer()).execute(command)
    else:
        with pytest.raises(erro) as capturado:
            balcao.use_case.execute(command)
        assert type(capturado.value) is erro

    assert balcao.links() == antes


def test_conta_pendente_em_duas_unidades_exige_as_duas(balcao: _Balcao) -> None:
    """O gerente da 1 vê a conta das duas, mas não a criaria: o requisito cobre cada unidade."""
    balcao.abrir("func-1-2", SetupTokenPurpose.INVITATION, "convite-func-1-2")
    antes = balcao.links()

    with pytest.raises(UnitNotVisibleError):
        balcao.use_case.execute(_command("gerente-1", "func-1-2"))

    assert balcao.links() == antes
    assert balcao.use_case.execute(_command("dono", "func-1-2")).setup_link


def test_redefinicao_aberta_nao_faz_a_conta_pendente(balcao: _Balcao) -> None:
    balcao.abrir("func-2", SetupTokenPurpose.PASSWORD_RESET, "reset")

    with pytest.raises(AccountNotPendingError):
        balcao.use_case.execute(_command("dono", "func-2"))


def test_conta_pendente_desativada_e_recusada(balcao: _Balcao) -> None:
    users = balcao.mundo.users.users
    users[UserId("func-1")] = users[UserId("func-1")].deactivate()

    with pytest.raises(AccountNotPendingError):
        balcao.use_case.execute(_command("dono"))


def test_o_link_nao_vai_para_o_log_nem_para_o_repr(
    balcao: _Balcao, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    result = balcao.use_case.execute(_command("dono"))

    assert "setup-1" in result.setup_link
    assert "setup-1" not in repr(result)
    assert "conta=func-1" in caplog.text
    assert "setup-1" not in caplog.text


def test_as_unidades_exigidas_sao_as_da_conta(balcao: _Balcao) -> None:
    autorizador = RecordingActionAuthorizer()
    balcao.abrir("func-1-2", SetupTokenPurpose.INVITATION, "convite-func-1-2")

    balcao.com(autorizador).execute(_command("dono", "func-1-2"))

    assert {p.unit_id for p in autorizador.calls} == {None, _U1, _U2}
