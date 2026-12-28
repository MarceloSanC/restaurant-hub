"""Testes do use case `authorize_action` — concept CA8 a CA12.

Esta é a suíte de maior valor da Stage. O que ela protege não é "a função roda",
e sim que **as checagens não se fundam** e que **a ordem não mude** — dois
defeitos que passariam por qualquer teste de caminho feliz e virariam falha de
isolamento em produção.
"""

from dataclasses import replace

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    AuthorizeActionCommand,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    PermissionDeniedError,
    TenantNotVisibleError,
    TenantScopeRequiredError,
    UnitNotFoundError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
    UserNotFoundError,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
    authorize_at_boundary,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import (
    TENANT_WIDE_PERMISSIONS,
    Permission,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_TENANT_A = RestaurantId("rest-a")
_TENANT_B = RestaurantId("rest-b")
_UNIT_A1 = UnitId("unit-a1")
_UNIT_A2 = UnitId("unit-a2")
_UNIT_B1 = UnitId("unit-b1")
_HASH = PasswordHash("hashed::x")


class _Fixture:
    """Dois tenants, duas unidades em A, uma em B, e um ator por papel."""

    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.units = InMemoryUnitRepository()
        self.units.add(Unit(id=_UNIT_A1, restaurant_id=_TENANT_A, name="Centro"))
        self.units.add(Unit(id=_UNIT_A2, restaurant_id=_TENANT_A, name="Praia"))
        self.units.add(Unit(id=_UNIT_B1, restaurant_id=_TENANT_B, name="Outra"))
        self.use_case = AuthorizeActionUseCase(self.users, self.units)

    def add_user(
        self,
        user_id: str,
        role: Role,
        tenant: RestaurantId | None,
        units: tuple[UnitId, ...] = (),
    ) -> User:
        user = User(
            id=UserId(user_id),
            email=Email(f"{user_id}@x.com"),
            role=role,
            tenant_id=tenant,
        )
        memberships = [UnitMembership(user_id=user.id, unit_id=u) for u in units]
        self.users.add(user, _HASH, memberships)
        return user


def _command(
    actor: str,
    permission: Permission = Permission.MANAGE_USERS,
    tenant: RestaurantId | None = _TENANT_A,
    unit: UnitId | None = _UNIT_A1,
) -> AuthorizeActionCommand:
    return AuthorizeActionCommand(
        actor_id=UserId(actor),
        permission=permission,
        tenant_id=tenant,
        unit_id=unit,
    )


# --------------------------------------------------------------------------
# CA8 — caminho feliz
# --------------------------------------------------------------------------


def test_manager_vinculado_a_unidade_e_autorizado() -> None:
    """CA8 — permissão concedida e unidade visível."""
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    actor = fixture.use_case.execute(_command("m"))

    assert actor.user_id == "m"
    assert actor.role is Role.MANAGER
    assert actor.actor_tenant_id == _TENANT_A
    assert actor.scope_tenant_id == _TENANT_A
    assert actor.scope_unit_id == _UNIT_A1


def test_resultado_devolve_o_escopo_validado_e_nao_so_o_ator() -> None:
    """Sem o escopo no result, a 2.4 teria de re-derivá-lo do request."""
    fixture = _Fixture()
    fixture.add_user("admin", Role.PLATFORM_ADMIN, None)

    actor = fixture.use_case.execute(
        _command("admin", Permission.MANAGE_PLATFORM, tenant=_TENANT_B, unit=_UNIT_B1)
    )

    assert actor.actor_tenant_id is None
    assert actor.scope_tenant_id == _TENANT_B
    assert actor.scope_unit_id == _UNIT_B1


# --------------------------------------------------------------------------
# CA9 — os dois eixos, e a precedência entre eles
# --------------------------------------------------------------------------


def test_employee_e_negado_por_rbac_mesmo_na_propria_unidade() -> None:
    """CA9 — eixo RBAC. `employee` não tem permissão alguma no mapa da 2.1."""
    fixture = _Fixture()
    fixture.add_user("e", Role.EMPLOYEE, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_command("e"))


def test_manager_e_negado_em_unidade_do_mesmo_tenant_sem_vinculo() -> None:
    """CA9 — eixo visibilidade. Ter permissão não implica enxergar a unidade."""
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitNotVisibleError):
        fixture.use_case.execute(_command("m", unit=_UNIT_A2))


def test_quem_falha_nos_dois_eixos_recebe_o_erro_do_rbac() -> None:
    """CA9 — a precedência é normativa, e é o que impede uma reordenação silenciosa.

    Se a visibilidade fosse avaliada antes do RBAC, este caso devolveria
    `UnitNotVisibleError`. Ambos negam, então só a asserção de **qual** erro
    sobe detecta a troca de ordem.
    """
    fixture = _Fixture()
    fixture.add_user("e", Role.EMPLOYEE, _TENANT_A)

    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_command("e", unit=_UNIT_A2))


def test_rbac_e_cobrado_antes_do_escopo_de_tenant() -> None:
    """Precedência entre os passos 2 e 3 — a que mais importa das seis.

    Não é preciosismo de ordem: os dois erros viram status HTTP diferentes na
    2.4, e com a ordem trocada o guard responde `TenantScopeRequiredError` a
    quem não tem permissão nenhuma — ou seja, informa a um chamador não
    autorizado qual escopo de tenant ele deveria ter declarado.

    Verificado por mutação: trocar os passos 2 e 3 derruba apenas este teste.
    """
    fixture = _Fixture()
    fixture.add_user("e", Role.EMPLOYEE, _TENANT_A, (_UNIT_A1,))

    # Falha nas DUAS checagens: papel sem permissão E tenant não declarado.
    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_command("e", tenant=None))


def test_ator_inexistente_e_rejeitado_antes_de_qualquer_checagem() -> None:
    fixture = _Fixture()

    with pytest.raises(UserNotFoundError):
        fixture.use_case.execute(_command("fantasma"))


# --------------------------------------------------------------------------
# CA10 — as quatro negativas de escopo
# --------------------------------------------------------------------------


def test_manager_agindo_sobre_outro_tenant_e_negado() -> None:
    """CA10.1 — isolamento multi-tenant no eixo de escopo."""
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(_command("m", tenant=_TENANT_B, unit=_UNIT_B1))


def test_manager_sem_declarar_tenant_e_negado() -> None:
    """CA10.2 — a checagem de tenant é exigência, não filtro opcional.

    Se rodasse só quando `tenant_id` fosse informado, omitir o campo viraria o
    caminho de escalada.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantScopeRequiredError):
        fixture.use_case.execute(_command("m", tenant=None))


def test_manager_sem_declarar_unidade_e_negado() -> None:
    """CA10.3 — papel escopado por unidade não tem autoridade tenant-wide.

    Sem esta guarda, um `manager` vinculado a uma única unidade obteria alcance
    sobre o tenant inteiro apenas omitindo `unit_id`.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitScopeRequiredError):
        fixture.use_case.execute(_command("m", unit=None))


def test_escopo_de_tenant_e_cobrado_antes_do_escopo_de_unidade() -> None:
    """A precedência entre os passos 3 e 4, que nenhum outro teste distingue.

    Os testes de CA10.2 e CA10.3 isolam uma checagem cada, então ambos passam
    mesmo com os dois passos trocados. Só um command que falha nas **duas** —
    sem tenant e sem unidade — revela qual roda primeiro. Verificado por mutação:
    trocar os passos derruba apenas este teste.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantScopeRequiredError):
        fixture.use_case.execute(_command("m", tenant=None, unit=None))


def test_hr_tambem_precisa_declarar_a_unidade() -> None:
    """`hr` não faz bypass de escopo — mesma regra do `manager`."""
    fixture = _Fixture()
    fixture.add_user("h", Role.HR, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitScopeRequiredError):
        fixture.use_case.execute(_command("h", unit=None))


def test_owner_pode_omitir_a_unidade() -> None:
    """CA10.4 — `owner` faz bypass de escopo dentro do próprio tenant."""
    fixture = _Fixture()
    fixture.add_user("o", Role.OWNER, _TENANT_A)

    actor = fixture.use_case.execute(_command("o", unit=None))

    assert actor.scope_unit_id is None


def test_owner_enxerga_unidade_do_proprio_tenant_sem_vinculo() -> None:
    """CA10.4 — bypass vale para as unidades do seu tenant, sem `UnitMembership`."""
    fixture = _Fixture()
    fixture.add_user("o", Role.OWNER, _TENANT_A)

    actor = fixture.use_case.execute(_command("o", unit=_UNIT_A2))

    assert actor.scope_unit_id == _UNIT_A2


def test_owner_nao_enxerga_unidade_de_outro_tenant() -> None:
    """CA10.4 — bypass é dentro do tenant, nunca entre tenants."""
    fixture = _Fixture()
    fixture.add_user("o", Role.OWNER, _TENANT_A)

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(_command("o", unit=_UNIT_B1))


def test_fuso_gravado_fora_da_base_nao_muda_a_decisao() -> None:
    """Auditoria do PR #232 — a autorização não depende do fuso da unidade.

    `US/Pacific-New` saiu do IANA na 2020b. Uma unidade com essa chave gravada é
    autorizada para quem a enxerga, e quem é de outro tenant recebe o erro de
    tenant, não um erro de fuso que ecoaria a chave.
    """
    fixture = _Fixture()
    fixture.units.add(
        Unit(
            id=UnitId("unit-a3"),
            restaurant_id=_TENANT_A,
            name="Antiga",
            timezone="US/Pacific-New",
        )
    )
    fixture.add_user("o", Role.OWNER, _TENANT_A)
    fixture.add_user("ob", Role.OWNER, _TENANT_B)

    actor = fixture.use_case.execute(_command("o", unit=UnitId("unit-a3")))
    assert actor.scope_unit_id == "unit-a3"

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(_command("ob", tenant=_TENANT_B, unit=UnitId("unit-a3")))


def test_unidade_alvo_inexistente_e_rejeitada() -> None:
    fixture = _Fixture()
    fixture.add_user("o", Role.OWNER, _TENANT_A)

    with pytest.raises(UnitNotFoundError):
        fixture.use_case.execute(_command("o", unit=UnitId("nao-existe")))


# --------------------------------------------------------------------------
# CA11 — platform_admin: enxerga tudo, pode pouco
# --------------------------------------------------------------------------


def test_platform_admin_enxerga_unidade_de_qualquer_tenant() -> None:
    """CA11 — bypass total de escopo, mesmo sem ter tenant."""
    fixture = _Fixture()
    fixture.add_user("admin", Role.PLATFORM_ADMIN, None)

    actor = fixture.use_case.execute(
        _command("admin", Permission.MANAGE_PLATFORM, tenant=_TENANT_B, unit=_UNIT_B1)
    )

    assert actor.scope_unit_id == _UNIT_B1


def test_platform_admin_pode_omitir_o_tenant() -> None:
    """CA11 — ele vive fora de qualquer tenant, então o passo 3 é pulado."""
    fixture = _Fixture()
    fixture.add_user("admin", Role.PLATFORM_ADMIN, None)

    actor = fixture.use_case.execute(
        _command("admin", Permission.MANAGE_PLATFORM, tenant=None, unit=None)
    )

    assert actor.scope_tenant_id is None


def test_platform_admin_nao_recebe_permissao_de_restaurante() -> None:
    """CA11 — a prova de que os dois eixos NÃO se confundem.

    O mesmo ator que enxerga toda unidade da plataforma é negado ao pedir uma
    capacidade operacional de restaurante: visibilidade ampla não vira permissão.
    """
    fixture = _Fixture()
    fixture.add_user("admin", Role.PLATFORM_ADMIN, None)

    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_command("admin", Permission.MANAGE_USERS, tenant=None, unit=None))


def test_platform_admin_com_par_tenant_unidade_incoerente_e_negado() -> None:
    """CA11 — bypass dispensa pertencimento, não coerência do alvo."""
    fixture = _Fixture()
    fixture.add_user("admin", Role.PLATFORM_ADMIN, None)

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(
            _command("admin", Permission.MANAGE_PLATFORM, tenant=_TENANT_B, unit=_UNIT_A1)
        )


def test_mensagem_de_tenant_invisivel_descreve_o_tenant_do_ator() -> None:
    """A mensagem compara o tenant do **ator** com o do alvo, não o alvo consigo.

    Sem esta asserção, inverter os argumentos produz uma mensagem plausível e
    errada — para o `platform_admin` ela chegou a afirmar que o ator pertencia a
    um tenant, quando ele não pertence a nenhum.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantNotVisibleError) as erro:
        fixture.use_case.execute(_command("m", tenant=_TENANT_A, unit=_UNIT_B1))

    assert _TENANT_A in str(erro.value)
    assert _TENANT_B in str(erro.value)


# --------------------------------------------------------------------------
# CA12 — a visibilidade não confia no filtro do repositório
# --------------------------------------------------------------------------


def test_vinculo_de_outro_usuario_nao_concede_visibilidade() -> None:
    """CA12 — mesmo com um repositório permissivo, o domínio casa user_id.

    Simula um adapter cuja query esqueceu o `WHERE user_id`. Se o use case
    filtrasse por conta própria, este teste passaria por acidente; ele passa
    porque `can_view_unit` casa usuário **e** unidade.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A)
    fixture.users.seed_membership(UnitMembership(user_id=UserId("outro"), unit_id=_UNIT_A1))
    fixture.users.leak_foreign_memberships = True

    with pytest.raises(UnitNotVisibleError):
        fixture.use_case.execute(_command("m", unit=_UNIT_A1))


# --------------------------------------------------------------------------
# CA4, CA5 — a dispensa de unidade é por permissão, nunca por papel
# --------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.MANAGER, Role.HR])
def test_permissao_tenant_wide_dispensa_declarar_a_unidade(role: Role) -> None:
    """CA4 — ramo verdadeiro da condição nova do passo 4.

    O catálogo de funções pertence ao restaurante, não à unidade, então exigir
    unidade o tornaria inalcançável para papel unit-scoped (ADR 3.4.0008 §1).
    """
    fixture = _Fixture()
    fixture.add_user("u", role, _TENANT_A, (_UNIT_A1,))

    actor = fixture.use_case.execute(_command("u", Permission.MANAGE_JOB_FUNCTIONS, unit=None))

    assert actor.scope_unit_id is None
    assert actor.scope_tenant_id == _TENANT_A


@pytest.mark.parametrize("role", [Role.MANAGER, Role.HR])
def test_permissao_unit_scoped_continua_exigindo_a_unidade(role: Role) -> None:
    """CA5 — ramo falso da condição nova: a dispensa não virou bypass de papel.

    O mesmo ator do teste acima, exercendo `MANAGE_STAFF`, segue negado por
    omissão da unidade. É o que mantém o raio de explosão em uma capacidade.
    """
    fixture = _Fixture()
    fixture.add_user("u", role, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitScopeRequiredError):
        fixture.use_case.execute(_command("u", Permission.MANAGE_STAFF, unit=None))


# --------------------------------------------------------------------------
# CA8 — os passos 3 e 5 seguem intactos, inclusive para permissão tenant-wide
# --------------------------------------------------------------------------


def test_passo_3_vale_para_permissao_tenant_wide() -> None:
    """CA8 — escopo de tenant não foi afrouxado: ator de outro tenant é negado."""
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(
            _command("m", Permission.MANAGE_JOB_FUNCTIONS, tenant=_TENANT_B, unit=None)
        )


def test_passo_3_ainda_exige_declarar_o_tenant_em_permissao_tenant_wide() -> None:
    """CA8 — "tenant-wide" é sobre unidade, não sobre tenant: omitir o tenant nega."""
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(TenantScopeRequiredError):
        fixture.use_case.execute(
            _command("m", Permission.MANAGE_JOB_FUNCTIONS, tenant=None, unit=None)
        )


def test_passo_5_vale_para_permissao_tenant_wide_quando_a_unidade_e_declarada() -> None:
    """CA8 — a dispensa remove uma exigência de nomear, não uma checagem.

    Declarada a unidade, a visibilidade continua rodando — e nega a unidade do
    mesmo tenant de que o ator não é membro.
    """
    fixture = _Fixture()
    fixture.add_user("m", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitNotVisibleError):
        fixture.use_case.execute(_command("m", Permission.MANAGE_JOB_FUNCTIONS, unit=_UNIT_A2))


# ---------------------------------------------------------------------------
# `authorize_at_boundary` — os dois oráculos fechados para quem é de fora (#47)
#
# Os casos espelham os de `test_http_dependencies.py` sobre o `IdentityGuard`,
# que passou a delegar a esta função; aqui o sujeito é a função em si, porque a
# fachada de acesso de staff a consome sem passar pelo guard HTTP.
# ---------------------------------------------------------------------------


def test_na_borda_ator_inexistente_vira_credencial_invalida() -> None:
    """`UserNotFoundError` do ator → 401, encadeado à causa."""
    fixture = _Fixture()

    with pytest.raises(InvalidAccessTokenError) as excinfo:
        authorize_at_boundary(fixture.use_case, _command("fantasma"))

    assert isinstance(excinfo.value.__cause__, UserNotFoundError)


def test_na_borda_unidade_inexistente_e_indistinguivel_de_invisivel() -> None:
    """`UnitNotFoundError` → `UnitNotVisibleError`, com ator e unidade na mensagem."""
    fixture = _Fixture()
    fixture.add_user("gerente", Role.MANAGER, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(UnitNotVisibleError) as excinfo:
        authorize_at_boundary(fixture.use_case, _command("gerente", unit=UnitId("nao-existe")))

    assert isinstance(excinfo.value.__cause__, UnitNotFoundError)
    assert "gerente" in str(excinfo.value)
    assert "nao-existe" in str(excinfo.value)


def test_na_borda_as_demais_negacoes_sobem_cruas() -> None:
    """Só os dois oráculos são traduzidos — a negação de RBAC sai como é."""
    fixture = _Fixture()
    fixture.add_user("func", Role.EMPLOYEE, _TENANT_A, (_UNIT_A1,))

    with pytest.raises(PermissionDeniedError) as excinfo:
        authorize_at_boundary(fixture.use_case, _command("func"))

    assert excinfo.value.__cause__ is None


def test_na_borda_o_caminho_feliz_devolve_o_resultado_do_use_case() -> None:
    fixture = _Fixture()
    fixture.add_user("gerente", Role.MANAGER, _TENANT_A, (_UNIT_A1,))
    command = _command("gerente")

    assert authorize_at_boundary(fixture.use_case, command) == fixture.use_case.execute(command)


# ---------------------------------------------------------------------------
# Toda negação nomeia quem e o quê (issue #155)
#
# A faixa 401/403 devolve corpo constante; a causa vai para o log (issue #26),
# e é a mensagem destas exceções que diz ali QUEM foi negado e SOBRE O QUÊ. Uma
# negação que perde um desses nomes continua negando, mas o log passa a atribuir
# a tentativa a ninguém — e investigar um acesso cross-tenant sem saber qual
# tenant, papel ou unidade estava em jogo é investigar no escuro.
#
# Os testes varrem papel x permissão em vez de um representante: a propriedade
# é "toda negação deste passo nomeia", não "a negação do manager nomeia". Os
# nomes são conferidos com `repr`, a forma que as mensagens usam, então um
# argumento trocado por `None` não passa por coincidência de substring.
# ---------------------------------------------------------------------------


def _bypassa_unidade(role: Role) -> bool:
    """Lê a regra de bypass do domínio, sem copiá-la para o teste."""
    tenant = None if role is Role.PLATFORM_ADMIN else _TENANT_A
    user = User(id=UserId("probe"), email=Email("probe@x.com"), role=role, tenant_id=tenant)
    return user.bypasses_unit_scope()


_PARES_CONCEDIDOS = [
    (role, permission)
    for role in Role
    for permission in sorted(role.permissions, key=lambda p: p.value)
]
_PARES_DE_TENANT = [(r, p) for r, p in _PARES_CONCEDIDOS if r is not Role.PLATFORM_ADMIN]
_PARES_ESCOPADOS_POR_UNIDADE = [
    (r, p)
    for r, p in _PARES_DE_TENANT
    if not _bypassa_unidade(r) and p not in TENANT_WIDE_PERMISSIONS
]
_PARES_NEGADOS = [
    (role, permission)
    for role in Role
    for permission in Permission
    if permission not in role.permissions
]


def _ator(fixture: _Fixture, role: Role) -> str:
    """Ator do papel, vinculado a `_UNIT_A1` quando o papel admite vínculo."""
    if role is Role.PLATFORM_ADMIN:
        fixture.add_user("ator", role, None)
    else:
        fixture.add_user("ator", role, _TENANT_A, (_UNIT_A1,))
    return "ator"


def _ids(pares: list[tuple[Role, Permission]]) -> list[str]:
    return [f"{r.value}-{p.value}" for r, p in pares]


def test_varreduras_nao_sao_vazias() -> None:
    """Guarda das varreduras abaixo: uma lista vazia as tornaria verdes à toa."""
    assert _PARES_NEGADOS
    assert _PARES_DE_TENANT
    assert _PARES_ESCOPADOS_POR_UNIDADE


@pytest.mark.parametrize("permission", list(Permission), ids=lambda p: p.value)
def test_ator_inexistente_e_nomeado_na_negacao(permission: Permission) -> None:
    """Passo 1 — a causa do 401 nomeia o sujeito do token que não existe mais."""
    fixture = _Fixture()

    with pytest.raises(UserNotFoundError) as erro:
        fixture.use_case.execute(_command("fantasma", permission))

    assert repr("fantasma") in str(erro.value)


@pytest.mark.parametrize(("role", "permission"), _PARES_NEGADOS, ids=_ids(_PARES_NEGADOS))
def test_negacao_de_rbac_nomeia_papel_e_permissao(role: Role, permission: Permission) -> None:
    """Passo 2 — todo par papel x permissão não concedida nomeia os dois."""
    fixture = _Fixture()
    ator = _ator(fixture, role)

    with pytest.raises(PermissionDeniedError) as erro:
        fixture.use_case.execute(_command(ator, permission))

    assert repr(role.value) in str(erro.value)
    assert repr(permission.value) in str(erro.value)


@pytest.mark.parametrize(("role", "permission"), _PARES_DE_TENANT, ids=_ids(_PARES_DE_TENANT))
def test_tenant_nao_declarado_e_negado_nomeando_o_papel(role: Role, permission: Permission) -> None:
    """Passo 3 — todo ator de tenant que omite o tenant é negado, e o papel é nomeado."""
    fixture = _Fixture()
    ator = _ator(fixture, role)

    with pytest.raises(TenantScopeRequiredError) as erro:
        fixture.use_case.execute(_command(ator, permission, tenant=None, unit=None))

    assert repr(role.value) in str(erro.value)


@pytest.mark.parametrize(("role", "permission"), _PARES_DE_TENANT, ids=_ids(_PARES_DE_TENANT))
def test_tenant_alheio_e_sempre_negado_nomeando_os_dois_tenants(
    role: Role, permission: Permission
) -> None:
    """Passo 3 — tenant alheio nega para todo papel e toda permissão que ele detém.

    Sem unidade alvo, o passo 3 é a única barreira de tenant (o domínio só
    compara tenants dentro de `can_view_unit`). A mensagem põe o tenant do
    **ator** ao lado do alvo; sem o do ator, o log não diz de onde veio o ataque.
    """
    fixture = _Fixture()
    ator = _ator(fixture, role)

    with pytest.raises(TenantNotVisibleError) as erro:
        fixture.use_case.execute(_command(ator, permission, tenant=_TENANT_B, unit=None))

    assert repr(_TENANT_A) in str(erro.value)
    assert repr(_TENANT_B) in str(erro.value)


@pytest.mark.parametrize(
    ("role", "permission"),
    _PARES_ESCOPADOS_POR_UNIDADE,
    ids=_ids(_PARES_ESCOPADOS_POR_UNIDADE),
)
def test_unidade_nao_declarada_e_negada_nomeando_o_papel(
    role: Role, permission: Permission
) -> None:
    """Passo 4 — papel sem bypass, permissão unit-scoped, unidade omitida: nega e nomeia."""
    fixture = _Fixture()
    ator = _ator(fixture, role)

    with pytest.raises(UnitScopeRequiredError) as erro:
        fixture.use_case.execute(_command(ator, permission, unit=None))

    assert repr(role.value) in str(erro.value)


@pytest.mark.parametrize(("role", "permission"), _PARES_CONCEDIDOS, ids=_ids(_PARES_CONCEDIDOS))
def test_unidade_inexistente_e_nomeada_dentro_e_na_borda(
    role: Role, permission: Permission
) -> None:
    """Passo 5 — a unidade procurada é nomeada na causa e na tradução da borda.

    Na borda, o 403 que fecha o oráculo de enumeração tem de nomear a mesma
    unidade que a causa encadeada: são as duas linhas do mesmo registro de log.
    """
    fixture = _Fixture()
    ator = _ator(fixture, role)
    tenant = None if role is Role.PLATFORM_ADMIN else _TENANT_A
    command = _command(ator, permission, tenant=tenant, unit=UnitId("nao-existe"))

    with pytest.raises(UnitNotFoundError) as causa:
        fixture.use_case.execute(command)
    with pytest.raises(UnitNotVisibleError) as na_borda:
        authorize_at_boundary(fixture.use_case, command)

    assert repr("nao-existe") in str(causa.value)
    assert causa.value.unit_id == "nao-existe"
    assert repr(ator) in str(na_borda.value)
    assert repr("nao-existe") in str(na_borda.value)
    assert isinstance(na_borda.value.__cause__, UnitNotFoundError)


@pytest.mark.parametrize(
    ("role", "permission"),
    _PARES_ESCOPADOS_POR_UNIDADE,
    ids=_ids(_PARES_ESCOPADOS_POR_UNIDADE),
)
def test_unidade_sem_vinculo_e_negada_nomeando_ator_e_unidade(
    role: Role, permission: Permission
) -> None:
    """Passo 5 — unidade do próprio tenant sem vínculo: nega, e nomeia ator e unidade."""
    fixture = _Fixture()
    ator = _ator(fixture, role)

    with pytest.raises(UnitNotVisibleError) as erro:
        fixture.use_case.execute(_command(ator, permission, unit=_UNIT_A2))

    assert repr(ator) in str(erro.value)
    assert repr(_UNIT_A2) in str(erro.value)


# --------------------------------------------------------------------------
# Issue #282 — o admin da plataforma age como dono de um restaurante (ADR 0.0.0029)
# --------------------------------------------------------------------------


def _acesso(
    permission: Permission,
    tenant: RestaurantId | None = _TENANT_A,
    unit: UnitId | None = None,
    acting: RestaurantId = _TENANT_A,
    actor: str = "adm",
) -> AuthorizeActionCommand:
    return AuthorizeActionCommand(
        actor_id=UserId(actor),
        permission=permission,
        tenant_id=tenant,
        unit_id=unit,
        acting_tenant_id=acting,
    )


def _fixture_com_admin() -> _Fixture:
    fixture = _Fixture()
    fixture.add_user("adm", Role.PLATFORM_ADMIN, None)
    return fixture


@pytest.mark.parametrize("permission", sorted(Role.OWNER.permissions))
def test_admin_em_acesso_detem_toda_permissao_do_dono_no_restaurante(
    permission: Permission,
) -> None:
    fixture = _fixture_com_admin()

    actor = fixture.use_case.execute(_acesso(permission, unit=_UNIT_A2))

    assert actor.user_id == "adm"
    assert actor.role is Role.OWNER
    assert actor.actor_tenant_id == _TENANT_A
    assert actor.scope_unit_id == _UNIT_A2


def test_admin_em_acesso_ve_toda_unidade_do_restaurante_sem_vinculo() -> None:
    fixture = _fixture_com_admin()

    for unidade in (_UNIT_A1, _UNIT_A2):
        assert fixture.use_case.execute(_acesso(Permission.MANAGE_STAFF, unit=unidade))


def test_admin_em_acesso_nao_alcanca_outro_restaurante() -> None:
    """Isolamento: o acesso vale só no restaurante escolhido."""
    fixture = _fixture_com_admin()

    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(_acesso(Permission.MANAGE_STAFF, tenant=_TENANT_B))
    with pytest.raises(TenantNotVisibleError):
        fixture.use_case.execute(_acesso(Permission.MANAGE_STAFF, unit=_UNIT_B1))
    with pytest.raises(TenantScopeRequiredError):
        fixture.use_case.execute(_acesso(Permission.MANAGE_STAFF, tenant=None, unit=_UNIT_B1))


def test_admin_em_acesso_perde_as_permissoes_de_plataforma() -> None:
    """A sessão de acesso não chama rota de `platform_admin` (ADR 0.0.0029)."""
    fixture = _fixture_com_admin()

    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_acesso(Permission.MANAGE_PLATFORM, tenant=None))


@pytest.mark.parametrize(
    ("role", "tenant"),
    [
        pytest.param(Role.OWNER, _TENANT_A, id="dono"),
        pytest.param(Role.MANAGER, _TENANT_A, id="gerente"),
        pytest.param(Role.EMPLOYEE, _TENANT_B, id="funcionario-de-outro-tenant"),
    ],
)
def test_acesso_como_dono_de_conta_que_nao_e_admin_e_credencial_invalida(
    role: Role, tenant: RestaurantId
) -> None:
    """A conta gravada é reconsultada: só `platform_admin` age como dono por acesso."""
    fixture = _Fixture()
    fixture.add_user("x", role, tenant)

    with pytest.raises(InvalidAccessTokenError):
        fixture.use_case.execute(_acesso(Permission.MANAGE_STAFF, unit=_UNIT_A1, actor="x"))


def test_sem_acesso_o_admin_continua_sem_permissao_de_restaurante() -> None:
    """Sessão normal do admin: nada muda (ADR 2.1.0002)."""
    fixture = _fixture_com_admin()

    with pytest.raises(PermissionDeniedError):
        fixture.use_case.execute(_command("adm", Permission.MANAGE_STAFF, unit=_UNIT_A1))


# --------------------------------------------------------------------------
# Issue #259 (ADR 0.0.0036) — conta desativada não age
# --------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.OWNER, Role.MANAGER, Role.HR, Role.EMPLOYEE])
def test_ator_desativado_e_credencial_invalida(role: Role) -> None:
    """401 e não 403: é o que tira o valor do access token ainda não vencido, em todo BC —
    staff e scheduling decidem por este mesmo use case. `view_own_schedule` é a permissão que
    todo papel detém: sem a regra, os quatro passariam."""
    fixture = _Fixture()
    ator = fixture.add_user("a", role, _TENANT_A, (_UNIT_A1,))
    pedido = _command("a", Permission.VIEW_OWN_SCHEDULE)
    fixture.use_case.execute(pedido)

    fixture.users.update_active(ator.deactivate())

    with pytest.raises(InvalidAccessTokenError):
        fixture.use_case.execute(pedido)


def test_admin_desativado_nao_age_nem_como_dono() -> None:
    fixture = _Fixture()
    admin = fixture.add_user("adm", Role.PLATFORM_ADMIN, None)
    como_dono = replace(_command("adm"), acting_tenant_id=_TENANT_A)
    fixture.use_case.execute(como_dono)

    fixture.users.update_active(admin.deactivate())

    for pedido in (como_dono, _command("adm", Permission.MANAGE_PLATFORM, tenant=None, unit=None)):
        with pytest.raises(InvalidAccessTokenError):
            fixture.use_case.execute(pedido)
