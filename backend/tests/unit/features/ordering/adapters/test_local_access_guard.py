"""`LocalAccessGuard` de ordering: o adapter isolado (L-OG1 a L-OG5) e a cadeia real.

A cadeia com identity em memória prova a matriz de papéis: todo papel do restaurante opera pedido
nas unidades dele, e só dono e gerente cadastram mesa (ADR 11.1.0002).
"""

import inspect
from collections.abc import Callable

import pytest

from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    PermissionDeniedError,
    TenantNotVisibleError,
    UnitNotVisibleError,
)
from restaurant_hub.features.identity.application.facade import (
    AccessGrant,
    AccessPrincipal,
    IdentityAccessFacade,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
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
from restaurant_hub.features.ordering.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TABLES,
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from tests.fakes.features.identity.access_principals import user_principal
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit


class _SpyFacade:
    """`IdentityAccessFacade` de mentira: guarda o pedido, devolve ou levanta o pré-montado."""

    def __init__(
        self, *, actor_tenant_id: str | None = "t1", error: Exception | None = None
    ) -> None:
        self.grant = AccessGrant(
            role="manager", actor_tenant_id=actor_tenant_id, scope_unit_id="u1"
        )
        self.error = error
        self.received: list[tuple[object, ...]] = []

    def authorize(
        self,
        principal: AccessPrincipal,
        permission: str,
        *,
        tenant_id: str | None,
        unit_id: str | None,
    ) -> AccessGrant:
        self.received.append((principal, permission, tenant_id, unit_id))
        if self.error is not None:
            raise self.error
        return self.grant


_ACTOR = AccessPrincipal(user_id="user-1", tenant_id="t1")


def _guard(
    facade: _SpyFacade | IdentityAccessFacade,
    authenticate: Callable[[object], AccessPrincipal] = lambda _: _ACTOR,
) -> LocalAccessGuard:
    return LocalAccessGuard(facade, authenticate)  # type: ignore[arg-type]


def _shape(owner: object, method: str) -> list[tuple[str, object, object]]:
    parameters = inspect.signature(getattr(owner, method)).parameters.items()
    return [(name, p.kind, p.default) for name, p in parameters if name != "self"]


@pytest.mark.parametrize("method", ["authenticate", "authorize"])
def test_o_adapter_tem_a_forma_do_port(method: str) -> None:
    assert _shape(LocalAccessGuard, method) == _shape(AccessGuard, method)
    assert _shape(_SpyFacade, "authorize") == _shape(IdentityAccessFacade, "authorize")


def test_l_og1_autenticar_repassa_o_pedido_e_o_principal() -> None:
    requests: list[object] = []

    def authenticate(request: object) -> AccessPrincipal:
        requests.append(request)
        return _ACTOR

    request = object()
    assert _guard(_SpyFacade(), authenticate).authenticate(request) is _ACTOR
    assert requests == [request]


def test_l_og1_a_recusa_de_identity_sobe_crua() -> None:
    error = UnitNotVisibleError("user-1", "u1")
    guard = _guard(_SpyFacade(error=error))

    with pytest.raises(UnitNotVisibleError) as refusal:
        guard.authorize(_ACTOR, PERMISSION_OPERATE_ORDERING, unit_id="u1")
    assert refusal.value is error


@pytest.mark.parametrize(("asked", "resolved"), [("t9", "t9"), (None, "t1")])
def test_l_og2_l_og4_l_og5_o_alvo_resolvido_vai_a_identity_e_volta_no_escopo(
    asked: str | None, resolved: str
) -> None:
    facade = _SpyFacade(actor_tenant_id="t-do-banco")
    guard = _guard(facade)

    scope = guard.authorize(_ACTOR, PERMISSION_OPERATE_ORDERING, tenant_id=asked, unit_id="u7")

    assert facade.received == [(_ACTOR, "operate_ordering", resolved, "u7")]
    assert (scope.tenant_id, scope.unit_id, scope.user_id) == (resolved, "u7", "user-1")


@pytest.mark.parametrize(
    ("actor_tenant", "asked"), [(None, "t1"), ("", "t1"), (None, None), ("t1", "")]
)
def test_l_og2_l_og5_sem_tenant_e_negado_mesmo_concedido(
    actor_tenant: str | None, asked: str | None
) -> None:
    guard = _guard(_SpyFacade(actor_tenant_id=actor_tenant))
    actor = AccessPrincipal(user_id="adm", tenant_id=actor_tenant)

    with pytest.raises(PermissionDeniedError, match=r"manager.*manage_tables"):
        guard.authorize(actor, PERMISSION_MANAGE_TABLES, tenant_id=asked, unit_id="u1")


def test_ator_que_nao_veio_do_guard_e_defeito_de_wiring() -> None:
    guard = _guard(_SpyFacade())

    with pytest.raises(TypeError, match="object"):
        guard.authorize(object(), PERMISSION_OPERATE_ORDERING, unit_id="u1")


# --- a cadeia real ---------------------------------------------------------------------------

_T1, _T2 = RestaurantId("t1"), RestaurantId("t2")


def _chain(
    role: Role, tenant: RestaurantId | None, unit: str | None
) -> tuple[LocalAccessGuard, AccessPrincipal]:
    """O guard sobre o `AuthorizeActionUseCase` real, e um ator membro de `unit`."""
    users, units = InMemoryUserRepository(), InMemoryUnitRepository()
    for unit_id, owner in (("u1", _T1), ("u2", _T1), ("x1", _T2)):
        units.add(Unit(id=UnitId(unit_id), restaurant_id=owner, name=unit_id))
    user_id = UserId("user-1")
    memberships = [UnitMembership(user_id=user_id, unit_id=UnitId(unit))] if unit else []
    users.add(
        User(id=user_id, email=Email("a@x.com"), role=role, tenant_id=tenant),
        PasswordHash("hashed::x"),
        memberships,
    )
    facade = IdentityAccessFacade(authorize_action=AuthorizeActionUseCase(users=users, units=units))
    return _guard(facade), user_principal(user_id, tenant)


@pytest.mark.parametrize(
    ("role", "tenant", "member_of", "operates", "manages"),
    [
        (Role.OWNER, _T1, None, None, None),
        (Role.MANAGER, _T1, "u1", None, None),
        (Role.HR, _T1, "u1", None, PermissionDeniedError),
        (Role.EMPLOYEE, _T1, "u1", None, PermissionDeniedError),
        (Role.MANAGER, _T1, "u2", UnitNotVisibleError, UnitNotVisibleError),
        (Role.HR, _T1, "u2", UnitNotVisibleError, PermissionDeniedError),
        (Role.EMPLOYEE, _T1, "u2", UnitNotVisibleError, PermissionDeniedError),
        (Role.PLATFORM_ADMIN, None, None, PermissionDeniedError, PermissionDeniedError),
        (Role.OWNER, _T2, None, TenantNotVisibleError, TenantNotVisibleError),
    ],
)
def test_cadeia_real_a_matriz_de_papeis(
    role: Role,
    tenant: RestaurantId | None,
    member_of: str | None,
    operates: type[Exception] | None,
    manages: type[Exception] | None,
) -> None:
    guard, actor = _chain(role, tenant, member_of)

    for permission, refusal in (
        (PERMISSION_OPERATE_ORDERING, operates),
        (PERMISSION_MANAGE_TABLES, manages),
    ):
        if refusal is None:
            assert guard.authorize(actor, permission, unit_id="u1").unit_id == "u1"
            continue
        with pytest.raises(refusal):
            guard.authorize(actor, permission, unit_id="u1")
