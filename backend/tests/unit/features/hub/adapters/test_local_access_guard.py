"""`LocalAccessGuard` do hub sobre a cadeia real de identity, com fakes (L-HG1 a L-HG4,
L-HU1 e L-HU2)."""

import pytest

from restaurant_hub.features.hub.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.features.hub.adapters.out.identity.local_unit_directory import (
    LocalUnitDirectory,
)
from restaurant_hub.features.hub.application.ports.out.access_guard import (
    PERMISSION_VIEW_HUB,
    AuthorizedScope,
)
from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.hub.domain.value_objects.identifiers import UnitId as HubUnitId
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    PermissionDeniedError,
    TenantNotVisibleError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
)
from restaurant_hub.features.identity.application.facade import (
    AccessGrant,
    AccessPrincipal,
    IdentityAccessFacade,
    IdentityVisibleUnitsFacade,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.get_my_account import (
    GetMyAccountUseCase,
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
from restaurant_hub.features.identity.domain.value_objects.unit_membership import UnitMembership
from tests.fakes.features.identity.access_principals import user_principal
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_T1, _T2 = RestaurantId("t1"), RestaurantId("t2")
_USER = UserId("user-1")
CENTRO = UnitRef(HubUnitId("u1"), "Centro", "America/Sao_Paulo")
AMAZONAS = UnitRef(HubUnitId("u2"), "Amazonas", "America/Manaus")
_UNITS = (
    Unit(id=UnitId("u1"), restaurant_id=_T1, name="Centro", timezone="America/Sao_Paulo"),
    Unit(id=UnitId("u2"), restaurant_id=_T1, name="Amazonas", timezone="America/Manaus"),
    Unit(id=UnitId("x1"), restaurant_id=_T2, name="Alheia", timezone="America/Sao_Paulo"),
)


def _refuse(_: object) -> AccessPrincipal:
    raise AssertionError("autenticação não esperada")


class _Chain:
    """O guard e o diretório sobre identity em memória, com um usuário."""

    def __init__(self, role: Role, tenant: RestaurantId | None, *members: str) -> None:
        users, units = InMemoryUserRepository(), InMemoryUnitRepository()
        for unit in _UNITS:
            units.add(unit)
        users.add(
            User(id=_USER, email=Email("a@x.com"), role=role, tenant_id=tenant),
            PasswordHash("hashed::x"),
            [UnitMembership(user_id=_USER, unit_id=UnitId(unit)) for unit in members],
        )
        self.actor = user_principal(_USER, tenant)
        self.guard = LocalAccessGuard(
            IdentityAccessFacade(authorize_action=AuthorizeActionUseCase(users=users, units=units)),
            _refuse,
        )
        self.directory = LocalUnitDirectory(
            IdentityVisibleUnitsFacade(
                GetMyAccountUseCase(
                    users=users, restaurants=InMemoryRestaurantRepository(), units=units
                )
            )
        )

    def ask(self, unit_id: str | None, tenant_id: str | None = None) -> AuthorizedScope:
        return self.guard.authorize(
            self.actor, PERMISSION_VIEW_HUB, tenant_id=tenant_id, unit_id=unit_id
        )


def test_l_hg1_autenticar_repassa_o_pedido_e_o_principal() -> None:
    requests: list[object] = []
    actor = AccessPrincipal(user_id="user-1", tenant_id="t1")

    def authenticate(request: object) -> AccessPrincipal:
        requests.append(request)
        return actor

    guard = LocalAccessGuard(_PermissiveAccess(), authenticate)  # type: ignore[arg-type]
    request = object()

    assert guard.authenticate(request) is actor
    assert requests == [request]


@pytest.mark.parametrize(
    ("role", "members", "unit_id", "refusal"),
    [
        (Role.OWNER, (), "u1", None),
        (Role.OWNER, (), "x1", TenantNotVisibleError),
        (Role.OWNER, (), "inexistente", UnitNotVisibleError),
        (Role.MANAGER, ("u1",), "u1", None),
        (Role.MANAGER, ("u1",), "u2", UnitNotVisibleError),
        (Role.MANAGER, ("u1",), "x1", TenantNotVisibleError),
        (Role.HR, ("u1",), "u1", PermissionDeniedError),
        (Role.EMPLOYEE, ("u1",), "u1", PermissionDeniedError),
    ],
)
def test_l_hg2_o_hub_e_do_dono_e_do_gerente_nas_unidades_deles(
    role: Role, members: tuple[str, ...], unit_id: str, refusal: type[Exception] | None
) -> None:
    chain = _Chain(role, _T1, *members)

    if refusal is None:
        assert chain.ask(unit_id) == AuthorizedScope(TenantId("t1"))
        return
    with pytest.raises(refusal):
        chain.ask(unit_id)


@pytest.mark.parametrize(
    ("role", "refusal"),
    [
        (Role.OWNER, None),
        (Role.MANAGER, UnitScopeRequiredError),
        (Role.HR, PermissionDeniedError),
        (Role.EMPLOYEE, PermissionDeniedError),
    ],
)
def test_l_hg3_sem_unidade_so_o_dono_passa(role: Role, refusal: type[Exception] | None) -> None:
    chain = _Chain(role, _T1)

    if refusal is None:
        assert chain.ask(None) == AuthorizedScope(TenantId("t1"))
        return
    with pytest.raises(refusal):
        chain.ask(None)


def test_l_hg4_o_restaurante_e_o_do_ator_e_outro_e_negado() -> None:
    chain = _Chain(Role.OWNER, _T1)

    assert chain.ask("u1", "t1") == chain.ask("u1")
    with pytest.raises(TenantNotVisibleError):
        chain.ask("x1", "t2")


class _PermissiveAccess:
    """Uma identity que concede tudo, para provar que o guard não depende só dela."""

    def __init__(self, actor_tenant_id: str | None = None) -> None:
        self.grant = AccessGrant(role="owner", actor_tenant_id=actor_tenant_id, scope_unit_id=None)

    def authorize(self, *_: object, **__: object) -> AccessGrant:
        return self.grant


@pytest.mark.parametrize(
    ("actor_tenant", "asked"), [(None, "t1"), ("", "t1"), (None, None), ("t1", "")]
)
def test_l_hg4_ator_sem_restaurante_e_negado_mesmo_concedido(
    actor_tenant: str | None, asked: str | None
) -> None:
    guard = LocalAccessGuard(_PermissiveAccess(actor_tenant), _refuse)  # type: ignore[arg-type]
    actor = AccessPrincipal(user_id="adm", tenant_id=actor_tenant)

    with pytest.raises(PermissionDeniedError, match=r"owner.*view_hub"):
        guard.authorize(actor, PERMISSION_VIEW_HUB, tenant_id=asked, unit_id="u1")


@pytest.mark.parametrize(
    ("role", "tenant", "members", "expected"),
    [
        (Role.OWNER, _T1, (), (AMAZONAS, CENTRO)),
        (Role.MANAGER, _T1, ("u1", "u2"), (AMAZONAS, CENTRO)),
        (Role.MANAGER, _T1, ("u1",), (CENTRO,)),
        (Role.MANAGER, _T1, (), ()),
        (Role.PLATFORM_ADMIN, None, (), ()),
    ],
)
def test_l_hu1_l_hu2_as_unidades_do_ator_por_nome(
    role: Role,
    tenant: RestaurantId | None,
    members: tuple[str, ...],
    expected: tuple[UnitRef, ...],
) -> None:
    chain = _Chain(role, tenant, *members)

    assert chain.directory.visible_units(chain.actor) == expected


def test_ator_que_nao_veio_do_guard_e_defeito_de_wiring() -> None:
    chain = _Chain(Role.OWNER, _T1)

    with pytest.raises(TypeError, match="object"):
        chain.guard.authorize(object(), PERMISSION_VIEW_HUB, unit_id="u1")
    with pytest.raises(TypeError, match="object"):
        chain.directory.visible_units(object())
