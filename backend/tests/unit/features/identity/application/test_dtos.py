"""Testes dos DTOs de comando e resultado (concept CA14).

Além da construção, o teste guarda duas propriedades que são contrato:

1. **Imutabilidade** — os DTOs atravessam camadas; um result mutável permitiria
   que o adapter alterasse a resposta depois da decisão do use case.
2. **Nenhum segredo em result** — verificado por introspecção dos campos, não
   por leitura humana, para que um campo novo com senha/hash quebre a suíte.
"""

import dataclasses
from collections.abc import Iterator
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from typing import get_args, get_type_hints

import pytest

from restaurant_hub.features.identity.application.dtos import (
    access_principal,
    commands,
    credentials,
    results,
    setup_tokens,
    tokens,
)
from restaurant_hub.features.identity.application.dtos import session as session_dto
from restaurant_hub.features.identity.application.dtos.commands import (
    AuthenticateUserCommand,
    AuthorizeActionCommand,
    CreateUnitCommand,
    CreateUserCommand,
    ProvisionAccountCommand,
    RevokeAllSessionsCommand,
    SendInvitationCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import (
    PasswordHash,
    SessionId,
)
from restaurant_hub.features.identity.application.dtos.results import (
    AccountNamesResult,
    AccountRoleResult,
    AccountSummaryResult,
    AuthenticationResult,
    AuthorizedActor,
    LoginEmailResult,
    ModuleSettingsResult,
    MyAccountResult,
    OpenedRestaurantResult,
    PlatformRestaurantResult,
    ProvisionedAccountResult,
    ProvisionedRestaurantResult,
    RestaurantSizeResult,
    SetupLinkResult,
    UnitAudienceResult,
    UnitResult,
    UnitTimezoneResult,
    UserResult,
    UserSummaryResult,
)
from restaurant_hub.features.identity.application.dtos.tokens import AccessTokenClaims
from restaurant_hub.features.identity.application.use_cases._owner_access import acting_tenant_of
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.new_password import NewPassword
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.stub_action_authorizers import TEST_ACTOR_ID

pytestmark = pytest.mark.unit

_RESULT_CLASSES = (
    UnitResult,
    UserResult,
    AuthenticationResult,
    AuthorizedActor,
    ProvisionedAccountResult,
    AccountRoleResult,
    AccountSummaryResult,
    ProvisionedRestaurantResult,
    UnitTimezoneResult,
    MyAccountResult,
    PlatformRestaurantResult,
    # Issue #322 — o e-mail de login, pela fachada (ADR 4.6.0001 §4).
    LoginEmailResult,
    # Issue #328 — a conta na listagem do restaurante (ADR 0.0.0035).
    UserSummaryResult,
    # Issue #451 — o link reemitido; `repr=False`, como o do convite.
    SetupLinkResult,
    # Stage 13.2 — o restaurante e o número de unidades, pela fachada (ADR 13.2.0001).
    RestaurantSizeResult,
    # Stage 13.6 — os módulos ligados do restaurante (ADR 13.6.0001).
    ModuleSettingsResult,
    # Stage 13.5 — o dono do cadastro público; o link tem `repr=False`, como o do convite.
    OpenedRestaurantResult,
    # Stage 9.7 — a unidade e quem ainda a alcança (ADR 9.7.0001 §4).
    UnitAudienceResult,
    # Issue #437 — o nome de quem lançou.
    AccountNamesResult,
)

# Prefixo dos módulos de entidade — o que um result nunca pode carregar.
_ENTITIES_MODULE = "restaurant_hub.features.identity.domain.entities"

# 7 commands (os 5 da 2.2 + RefreshSessionCommand e RevokeSessionCommand da 2.4)
# + 5 results + Session + IssuedRefreshToken + AccessTokenClaims +
# UserCredentials. Guarda contra o teste de imutabilidade virar vácuo.
# 16 até a 2.4; a Stage 2.5 acrescenta `IssuedSetupToken`, `PasswordSetupToken` e
# os três commands do fluxo de convite/redefinição.
#
# O número só fecha porque `setup_tokens` entrou na tupla de módulos varridos —
# 19 "fechava" antes por acidente, contando os três commands e ignorando os dois
# DTOs novos. Um DTO fora da varredura é pior que um número errado: `frozen` some
# sem ninguém notar, e `PasswordSetupToken` é justamente o registro que carrega
# `consumed_at`, isto é, a prova de uso único.
#
# 21 até a 2.5; a Stage 3.5 acrescenta `ProvisionAccountCommand`,
# `SendInvitationCommand`, `RevokeAllSessionsCommand` e `ProvisionedAccountResult`.
#
# 25 até a 3.5; a Stage 3.8 acrescenta `GetAccountRoleCommand` e `AccountRoleResult`.
#
# 27 até a 3.8; a issue #67 troca `CreateRestaurantCommand` e `RestaurantResult`
# por `ProvisionRestaurantCommand` e `ProvisionedRestaurantResult`.
# 28 desde a Stage 2.7, que acrescenta `InviteOwnerCommand`.
# 30 desde a issue #198, que acrescenta `GetUnitTimezoneCommand` e `UnitTimezoneResult`.
# 32 desde a Stage 3.10, que acrescenta `FindAccountByEmailCommand` e
# `AccountSummaryResult`.
# 34 desde a issue #258, que acrescenta `GetMyAccountCommand` e `MyAccountResult`.
# 37 desde a issue #282, que acrescenta `StartImpersonationCommand`,
# `ListPlatformRestaurantsCommand` e `PlatformRestaurantResult`.
# 38 desde a issue #236, que acrescenta `ChangeUnitTimezoneCommand`.
# 40 desde a issue #322, que acrescenta `GetLoginEmailsCommand` e `LoginEmailResult`.
# 43 desde a issue #328, que acrescenta `ListUsersCommand`, `UpdateUserAccessCommand` e
# `UserSummaryResult`.
# 44 desde a issue #259, que acrescenta `ChangeAccountStatusCommand`.
# 46 desde a Stage 13.2, que acrescenta `ReadRestaurantDirectoryCommand` e
# `RestaurantSizeResult`.
# 49 desde a Stage 13.6, que acrescenta `GetModuleSettingsCommand`,
# `UpdateModuleSettingsCommand` e `ModuleSettingsResult`.
# 52 desde a issue #75: `AccessPrincipal` (antes na fachada), `AuthorizeSystemActionCommand` e
# `IssueSystemActorCommand`.
# 55 desde a Stage 13.5, que acrescenta `CheckEmailRegisteredCommand`, `OpenRestaurantCommand` e
# `OpenedRestaurantResult`.
# 56 desde a Stage 11.4, que acrescenta `ReadModuleSettingsCommand`.
# 58 desde a Stage 9.7, que acrescenta `ReadUnitAudienceCommand` e `UnitAudienceResult`.
# 61 desde a issue #437, que acrescenta `ChangeMyNameCommand`, `ReadAccountNamesCommand` e
# `AccountNamesResult`.
# 64 desde a issue #451, que acrescenta `CorrectOwnerEmailCommand`, `ReissueSetupLinkCommand` e
# `SetupLinkResult`.
_TOTAL_DE_DTOS = 64


def test_create_user_command_tem_unit_ids_vazio_por_padrao() -> None:
    """A maioria dos usuários nasce sem vínculo; exigir a lista seria ruído."""
    command = CreateUserCommand(
        actor_id=TEST_ACTOR_ID,
        email=Email("dono@x.com"),
        new_password=NewPassword("s3nha-de-teste"),
        role=Role.OWNER,
        tenant_id=RestaurantId("rest-1"),
    )
    assert command.unit_ids == ()


def test_authorize_action_command_tem_alvo_opcional_no_tipo() -> None:
    """Opcional no tipo, obrigatório na regra — quem exige é o use case (§5.6)."""
    command = AuthorizeActionCommand(
        actor_id=UserId("user-1"),
        permission=Permission.MANAGE_USERS,
    )
    assert command.tenant_id is None
    assert command.unit_id is None


def test_commands_carregam_os_campos_declarados() -> None:
    """Construção de cada command com todos os campos preenchidos."""

    unit_command = CreateUnitCommand(
        actor_id=TEST_ACTOR_ID, restaurant_id=RestaurantId("rest-1"), name="Centro"
    )
    assert unit_command.restaurant_id == "rest-1"
    # Issue #198 — sem fuso declarado, o command leva o default do domínio.
    assert unit_command.timezone == "America/Sao_Paulo"

    auth_command = AuthenticateUserCommand(
        email=Email("dono@x.com"), plain_password="s3nha", origin="203.0.113.7"
    )
    assert auth_command.email.value == "dono@x.com"

    authorize = AuthorizeActionCommand(
        actor_id=UserId("user-1"),
        permission=Permission.MANAGE_USERS,
        tenant_id=RestaurantId("rest-1"),
        unit_id=UnitId("unit-1"),
    )
    assert authorize.unit_id == "unit-1"


def test_commands_da_3_5_carregam_os_campos_declarados() -> None:
    """Os três commands do vínculo de login (Stage 3.5)."""
    provision = ProvisionAccountCommand(
        email=Email("func@x.com"),
        role=Role.EMPLOYEE,
        tenant_id=RestaurantId("rest-1"),
        unit_ids=(UnitId("unit-1"),),
        handed_over=True,
    )
    assert provision.handed_over is True
    assert provision.unit_ids == ("unit-1",)

    send = SendInvitationCommand(
        user_id=UserId("user-9"),
        email=Email("func@x.com"),
        setup_link="https://x/definir-senha?token=t",
    )
    assert send.user_id == "user-9"
    assert send.setup_link.endswith("token=t")
    # `repr=False`: o link é credencial bearer viva.
    assert "token=t" not in repr(send)

    assert RevokeAllSessionsCommand(user_id=UserId("user-1")).user_id == "user-1"


def test_provision_account_command_nao_tem_default_para_o_canal() -> None:
    """`handed_over` sem default: quem provisiona **decide** o prazo do link.

    Um default (`False`) faria o canal `link` herdar silenciosamente o prazo de
    e-mail quando alguém esquecesse o argumento — e o link em mãos expiraria
    antes de a pessoa começar.
    """
    campos = {campo.name: campo for campo in dataclasses.fields(ProvisionAccountCommand)}
    assert campos["handed_over"].default is dataclasses.MISSING
    assert campos["unit_ids"].default is dataclasses.MISSING


def test_results_carregam_os_campos_declarados() -> None:
    """Construção de cada result com todos os campos preenchidos."""
    now = datetime(2026, 7, 18, 12, 0, tzinfo=UTC)

    assert (
        UnitResult(
            id=UnitId("unit-1"),
            restaurant_id=RestaurantId("rest-1"),
            name="Centro",
            timezone="America/Sao_Paulo",
        ).restaurant_id
        == "rest-1"
    )

    user_result = UserResult(
        id=UserId("user-1"),
        email=Email("dono@x.com"),
        role=Role.OWNER,
        tenant_id=RestaurantId("rest-1"),
        unit_ids=(UnitId("unit-1"),),
    )
    assert user_result.unit_ids == ("unit-1",)

    authentication = AuthenticationResult(
        access_token="access",
        refresh_token="refresh",
        access_token_expires_at=now,
        refresh_token_expires_at=now,
        user_id=UserId("user-1"),
    )
    assert authentication.refresh_token == "refresh"

    actor = AuthorizedActor(
        user_id=UserId("user-1"),
        role=Role.MANAGER,
        actor_tenant_id=RestaurantId("rest-1"),
        scope_tenant_id=RestaurantId("rest-1"),
        scope_unit_id=UnitId("unit-1"),
    )
    assert actor.scope_unit_id == "unit-1"

    provisioned = ProvisionedAccountResult(
        user=user_result, setup_link="https://x/definir-senha?token=setup-1"
    )
    assert provisioned.user is user_result
    assert provisioned.setup_link.endswith("token=setup-1")
    # O carve-out da 3.5 é contido pelo `repr=False`: o link não sai em traceback.
    assert "setup-1" not in repr(provisioned)


def test_authorized_actor_separa_tenant_do_ator_do_tenant_alvo() -> None:
    """Um platform_admin não tem tenant, mas age sobre um — os campos são distintos.

    Colapsar os dois faria a 2.4 receber `None` justamente para o papel que atua
    entre tenants, e ela teria de re-derivar o alvo do request.
    """
    actor = AuthorizedActor(
        user_id=UserId("admin-1"),
        role=Role.PLATFORM_ADMIN,
        actor_tenant_id=None,
        scope_tenant_id=RestaurantId("rest-9"),
        scope_unit_id=None,
    )
    assert actor.actor_tenant_id is None
    assert actor.scope_tenant_id == "rest-9"


def test_dtos_sao_imutaveis() -> None:
    """DTO mutável permitiria alterar a resposta depois da decisão do use case."""
    command = CreateUnitCommand(
        actor_id=TEST_ACTOR_ID, restaurant_id=RestaurantId("rest-1"), name="Centro"
    )
    with pytest.raises(FrozenInstanceError):
        command.name = "Outra"  # type: ignore[misc]

    result = UnitResult(
        id=UnitId("unit-1"),
        restaurant_id=RestaurantId("rest-1"),
        name="Centro",
        timezone="America/Sao_Paulo",
    )
    with pytest.raises(FrozenInstanceError):
        result.name = "Outra"  # type: ignore[misc]


def test_todo_dto_da_camada_e_frozen() -> None:
    """A imutabilidade vale para **todos** os DTOs, não só os dois testados acima.

    Verificado por introspecção porque a checagem por instância cobre só o que
    alguém lembrou de instanciar: mutação real mostrou que tirar `frozen=True`
    de `AuthorizedActor`, `AuthenticationResult`, `UserResult`,
    `CreateUserCommand` e `AuthorizeActionCommand` mantinha a suíte verde. Os
    dois primeiros são justamente a decisão de autorização e o portador do
    refresh token, que a 2.4 recebe e não pode poder alterar.
    """
    modulos = (
        access_principal,
        commands,
        results,
        session_dto,
        tokens,
        credentials,
        setup_tokens,
    )
    encontrados = 0

    for modulo in modulos:
        for nome, obj in vars(modulo).items():
            if (
                dataclasses.is_dataclass(obj)
                and isinstance(obj, type)
                and not nome.startswith("_")
                and obj.__module__ == modulo.__name__
            ):
                encontrados += 1
                assert obj.__dataclass_params__.frozen, f"{nome} não é frozen"

    # Guarda contra o teste virar vácuo se os módulos forem reorganizados.
    assert encontrados == _TOTAL_DE_DTOS


def _tipos_folha(annotation: object) -> Iterator[object]:
    """Desmonta `X | None`, `tuple[X, ...]` etc. até os tipos folha."""
    args = get_args(annotation)
    if not args:
        yield annotation
        return
    for arg in args:
        yield from _tipos_folha(arg)


def _assert_sem_segredo_nem_entidade(cls: type, caminho: str) -> None:
    """Falha se `cls` expuser senha/hash ou entidade de domínio, em qualquer nível.

    A checagem é **recursiva** de propósito: um campo `credentials:
    UserCredentials` esconderia um `PasswordHash` um nível abaixo, e uma
    verificação só do tipo de topo passaria batido.
    """
    for nome, annotation in get_type_hints(cls).items():
        assert not any(
            pista in nome.lower() for pista in ("password", "senha", "hash", "secret")
        ), f"{caminho}.{nome} tem nome de segredo"

        for folha in _tipos_folha(annotation):
            assert folha is not PasswordHash, f"{caminho}.{nome} carrega PasswordHash"

            modulo = getattr(folha, "__module__", "") or ""
            assert not modulo.startswith(_ENTITIES_MODULE), (
                f"{caminho}.{nome} carrega a entidade de domínio {folha!r} "
                "— use case devolve DTO, nunca entidade (LAYOUT §7)"
            )

            if dataclasses.is_dataclass(folha) and isinstance(folha, type):
                _assert_sem_segredo_nem_entidade(folha, f"{caminho}.{nome}")


def test_nenhum_result_expoe_senha_hash_ou_entidade() -> None:
    """CA14 — por introspecção recursiva.

    Duas classes de vazamento precisam quebrar a suíte, não só a óbvia:
    um `PasswordHash` aninhado dentro de outro DTO, e uma **entidade de domínio**
    devolvida por use case (LAYOUT §7 / CLAUDE.md §6). Uma checagem rasa, por
    nome exato e só do tipo de topo, deixa as duas passarem.
    """
    for result_class in _RESULT_CLASSES:
        _assert_sem_segredo_nem_entidade(result_class, result_class.__name__)


def test_modulo_de_results_declara_exatamente_os_esperados() -> None:
    """Guarda a lista: result novo entra conscientemente na checagem de segredo.

    Cinco até a 2.5; a 3.5 acrescenta `ProvisionedAccountResult` — cujo
    `setup_link: str` passa na varredura de nome/tipo-folha abaixo por desenho:
    o que o contém é o `repr=False`, asserido em `test_results_carregam_os_campos_declarados`
    e nos testes do use case, não esta varredura. A 3.8 acrescenta
    `AccountRoleResult` (só o `Role`). A issue #67 acrescenta
    `ProvisionedRestaurantResult` (restaurante + o `UserResult` do dono).

    O filtro por `__module__` é necessário — `vars(results)` também enxerga os VOs
    de domínio importados (`Email` é dataclass), que não são results.
    """
    declarados = {
        nome
        for nome, obj in vars(results).items()
        if dataclasses.is_dataclass(obj)
        and not nome.startswith("_")
        and obj.__module__ == results.__name__
    }
    assert declarados == {cls.__name__ for cls in _RESULT_CLASSES}


def test_identificadores_da_camada_distinguem_hash_de_senha_em_claro() -> None:
    """`PasswordHash` e `SessionId` são `NewType`: distinção estática, `str` em runtime.

    O valor de negócio está no type-check (impedir passar senha onde se espera
    hash); em runtime a checagem possível é a transparência, que é o que garante
    que persistir/serializar continue trivial.
    """
    password_hash = PasswordHash("hashed::s3nha")
    session_id = SessionId("sess-1")
    assert password_hash == "hashed::s3nha"
    assert isinstance(password_hash, str)
    assert isinstance(session_id, str)


# Stage 2.7 (concept CA02) — os commands dos use cases que agem em nome de um ator.
# `AuthorizeActionCommand` também começa por `actor_id`, mas é o pedido de
# autorização em si (a decisão), não um command que a declara: fica de fora por nome.
# `GetMyAccountCommand` (issue #258) carrega o ator porque ele **é** o alvo, e o use
# case não autoriza — exclusão nomeada do ADR 0.0.0020 (ADR 0.0.0026 §4): fora também.
_COMMANDS_QUE_AGEM_POR_ATOR = frozenset(
    {
        "ProvisionRestaurantCommand",
        "CreateUnitCommand",
        # Issue #236 — o dono altera o fuso de uma unidade.
        "ChangeUnitTimezoneCommand",
        "CreateUserCommand",
        "InviteUserCommand",
        "InviteOwnerCommand",
        # Issue #282 (ADR 0.0.0029) — as duas ações de plataforma do acesso como dono.
        "StartImpersonationCommand",
        "ListPlatformRestaurantsCommand",
        # Issue #328 (ADR 0.0.0035) — listar as contas e editar o acesso de uma.
        "ListUsersCommand",
        # Stage 13.6 (ADR 13.6.0001) — ler e gravar os módulos ligados.
        "GetModuleSettingsCommand",
        "UpdateModuleSettingsCommand",
        "UpdateUserAccessCommand",
        # Issue #259 (ADR 0.0.0036) — desativar e reativar conta.
        "ChangeAccountStatusCommand",
        # Issue #451 (ADR 0.0.0040) — a plataforma corrige o e-mail de um dono pendente.
        "CorrectOwnerEmailCommand",
        # Issue #451 (ADR 0.0.0040) — outro link para uma conta pendente.
        "ReissueSetupLinkCommand",
    }
)


def test_os_commands_com_ator_sao_exatamente_os_que_agem_por_ele() -> None:
    """CA02 — derivado do módulo, não de uma lista que só cresce à mão.

    Um command novo que ganhe `actor_id` sem entrar aqui, ou um dos que agem por um
    ator que o perca, reprova: os dois lados da totalidade.
    """
    com_ator = {
        nome
        for nome, obj in vars(commands).items()
        if dataclasses.is_dataclass(obj)
        and isinstance(obj, type)
        and "actor_id" in {campo.name for campo in dataclasses.fields(obj)}
    }

    # Os dois do próprio ator não autorizam: a exclusão é nomeada (ADRs 0.0.0026 e 0.0.0039).
    do_proprio_ator = {"GetMyAccountCommand", "ChangeMyNameCommand"}
    assert com_ator - {"AuthorizeActionCommand"} - do_proprio_ator == _COMMANDS_QUE_AGEM_POR_ATOR


@pytest.mark.parametrize("nome", sorted(_COMMANDS_QUE_AGEM_POR_ATOR))
def test_ator_e_o_primeiro_campo_e_nao_tem_default(nome: str) -> None:
    """CA02 / concept R6 — sem ator, sem command: quem não o informa nem o forma."""
    classe = getattr(commands, nome)
    primeiro = dataclasses.fields(classe)[0]

    assert primeiro.name == "actor_id"
    assert primeiro.default is dataclasses.MISSING
    assert primeiro.default_factory is dataclasses.MISSING
    with pytest.raises(TypeError, match="actor_id"):
        classe()


# Issue #282 (ADR 0.0.0029) — a coerência da claim `act` mora nas claims, uma cópia só.
_REST_1 = RestaurantId("rest-1")


def _claims_com_act(
    *,
    act: str = "adm-1",
    role: Role = Role.OWNER,
    tenant: RestaurantId | None = _REST_1,
) -> AccessTokenClaims:
    return AccessTokenClaims(
        subject=UserId("adm-1"),
        role=role,
        tenant_id=tenant,
        session_id=SessionId("s"),
        expires_at=datetime(2026, 12, 12, tzinfo=UTC),
        act_subject=UserId(act),
    )


def test_claims_de_acesso_expoem_o_tenant_em_que_o_admin_age() -> None:
    acesso = _claims_com_act()
    normal = AccessTokenClaims(
        subject=UserId("dono"),
        role=Role.OWNER,
        tenant_id=RestaurantId("rest-1"),
        session_id=SessionId("s"),
        expires_at=datetime(2026, 12, 12, tzinfo=UTC),
    )

    assert acting_tenant_of(acesso) == "rest-1"
    assert normal.act_subject is None
    assert acting_tenant_of(normal) is None


@pytest.mark.parametrize(
    "campos",
    [
        pytest.param({"act": "outro"}, id="act-diferente-do-sub"),
        pytest.param({"role": Role.MANAGER}, id="papel-que-nao-e-dono"),
        pytest.param({"role": Role.PLATFORM_ADMIN, "tenant": None}, id="papel-de-admin"),
        pytest.param({"tenant": None}, id="sem-tenant"),
    ],
)
def test_claims_com_act_incoerente_nao_se_formam(campos: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="act"):
        _claims_com_act(**campos)  # type: ignore[arg-type]
