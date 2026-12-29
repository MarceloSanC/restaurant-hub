"""`LocalAccessGuard` de billing: o adapter isolado (L-BG1 a L-BG6) e a cadeia real.

A cadeia com identity em memória prova a matriz: a assinatura do restaurante é só do dono; a
plataforma, só do admin em sessão própria (ADR 13.2.0001).
"""

import inspect
from collections.abc import Callable

import pytest

from restaurant_hub.features.billing.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PLATFORM,
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    PermissionDeniedError,
    TenantNotVisibleError,
)
from restaurant_hub.features.identity.application.facade import (
    AccessGrant,
    AccessPrincipal,
    IdentityAccessFacade,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role
from tests.fakes.features.identity.access_principals import user_principal
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit


class _SpyFacade:
    """`IdentityAccessFacade` de mentira: guarda o pedido, devolve ou levanta o pré-montado."""

    def __init__(
        self, *, actor_tenant_id: str | None = "t1", error: Exception | None = None
    ) -> None:
        self.grant = AccessGrant(role="owner", actor_tenant_id=actor_tenant_id, scope_unit_id=None)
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


_OWNER = AccessPrincipal(user_id="user-1", tenant_id="t1")
_ADMIN = AccessPrincipal(user_id="adm", tenant_id=None)


def _guard(
    facade: _SpyFacade | IdentityAccessFacade,
    authenticate: Callable[[object], AccessPrincipal] = lambda _: _OWNER,
) -> LocalAccessGuard:
    return LocalAccessGuard(facade, authenticate)  # type: ignore[arg-type]


def _shape(owner: object, method: str) -> list[tuple[str, object, object]]:
    parameters = inspect.signature(getattr(owner, method)).parameters.items()
    return [(name, p.kind, p.default) for name, p in parameters if name != "self"]


@pytest.mark.parametrize("method", ["authenticate", "authorize_tenant", "authorize_platform"])
def test_o_adapter_tem_a_forma_do_port(method: str) -> None:
    assert _shape(LocalAccessGuard, method) == _shape(AccessGuard, method)
    assert _shape(_SpyFacade, "authorize") == _shape(IdentityAccessFacade, "authorize")


def test_l_bg1_autenticar_repassa_o_pedido_e_o_principal() -> None:
    requests: list[object] = []

    def authenticate(request: object) -> AccessPrincipal:
        requests.append(request)
        return _OWNER

    request = object()
    assert _guard(_SpyFacade(), authenticate).authenticate(request) is _OWNER
    assert requests == [request]


def test_l_bg1_a_recusa_de_identity_sobe_crua() -> None:
    error = TenantNotVisibleError("user-1", "t1")
    guard = _guard(_SpyFacade(error=error))

    with pytest.raises(TenantNotVisibleError) as tenant:
        guard.authorize_tenant(_OWNER, PERMISSION_MANAGE_TENANT)
    with pytest.raises(TenantNotVisibleError) as platform:
        guard.authorize_platform(_ADMIN)
    assert tenant.value is platform.value is error


@pytest.mark.parametrize(("asked", "resolved"), [("t9", "t9"), (None, "t1")])
def test_l_bg2_l_bg3_l_bg4_o_alvo_resolvido_vai_a_identity_e_volta(
    asked: str | None, resolved: str
) -> None:
    facade = _SpyFacade(actor_tenant_id="t-do-banco")

    scope = _guard(facade).authorize_tenant(_OWNER, PERMISSION_MANAGE_TENANT, tenant_id=asked)

    assert facade.received == [(_OWNER, "manage_tenant", resolved, None)]
    assert (scope.tenant_id, scope.user_id) == (resolved, "user-1")


@pytest.mark.parametrize(
    ("actor_tenant", "asked"), [(None, "t1"), ("", "t1"), (None, None), ("t1", "")]
)
def test_l_bg4_sem_tenant_e_negado_mesmo_concedido(
    actor_tenant: str | None, asked: str | None
) -> None:
    guard = _guard(_SpyFacade(actor_tenant_id=actor_tenant))
    actor = AccessPrincipal(user_id="adm", tenant_id=actor_tenant)

    with pytest.raises(PermissionDeniedError, match=r"owner.*manage_tenant"):
        guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT, tenant_id=asked)


@pytest.mark.parametrize("permission", [PERMISSION_MANAGE_PLATFORM, "manage_staff"])
def test_l_bg5_outra_permissao_nao_chega_a_identity(permission: str) -> None:
    facade = _SpyFacade()

    with pytest.raises(ValueError, match=permission):
        _guard(facade).authorize_tenant(_OWNER, permission)
    assert facade.received == []


def test_l_bg6_a_plataforma_vai_sem_tenant_e_com_o_principal_inteiro() -> None:
    """Sem o `acting_tenant_id`, identity leria o admin como admin, e não como dono."""
    facade = _SpyFacade(actor_tenant_id=None)
    acting = AccessPrincipal(user_id="adm", tenant_id="t1", acting_tenant_id="t1")

    assert _guard(facade).authorize_platform(acting).user_id == "adm"
    ((principal, *target),) = facade.received
    assert principal is acting
    assert target == ["manage_platform", None, None]


def test_ator_que_nao_veio_do_guard_e_defeito_de_wiring() -> None:
    guard = _guard(_SpyFacade())

    with pytest.raises(TypeError, match="object"):
        guard.authorize_tenant(object(), PERMISSION_MANAGE_TENANT)
    with pytest.raises(TypeError, match="object"):
        guard.authorize_platform(object())


# --- a cadeia real ---------------------------------------------------------------------------


def _chain(
    role: Role, tenant: str | None, *, acting: str | None = None
) -> tuple[LocalAccessGuard, AccessPrincipal]:
    """O guard sobre o `AuthorizeActionUseCase` real, e um ator do papel dado."""
    users = InMemoryUserRepository()
    user_id = UserId("user-1")
    account_tenant = RestaurantId(tenant) if tenant is not None else None
    users.add(
        User(id=user_id, email=Email("a@x.com"), role=role, tenant_id=account_tenant),
        PasswordHash("hashed::x"),
        [],
    )
    facade = IdentityAccessFacade(
        authorize_action=AuthorizeActionUseCase(users=users, units=InMemoryUnitRepository())
    )
    return _guard(facade), user_principal(user_id, acting or tenant, acting_tenant_id=acting)


@pytest.mark.parametrize("role", list(Role))
def test_cadeia_real_a_assinatura_e_do_dono_e_a_plataforma_e_do_admin(role: Role) -> None:
    is_admin = role is Role.PLATFORM_ADMIN
    guard, actor = _chain(role, None if is_admin else "t1")

    if role is Role.OWNER:
        assert guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT).tenant_id == "t1"
    else:
        with pytest.raises(PermissionDeniedError):
            guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    if is_admin:
        assert guard.authorize_platform(actor).user_id == "user-1"
    else:
        with pytest.raises(PermissionDeniedError):
            guard.authorize_platform(actor)


def test_cadeia_real_o_admin_que_entrou_como_dono_age_como_dono() -> None:
    guard, actor = _chain(Role.PLATFORM_ADMIN, None, acting="t1")

    assert guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT).tenant_id == "t1"
    with pytest.raises(PermissionDeniedError):
        guard.authorize_platform(actor)


def test_cadeia_real_o_dono_nao_alcanca_outro_restaurante() -> None:
    guard, actor = _chain(Role.OWNER, "t1")

    with pytest.raises(TenantNotVisibleError):
        guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT, tenant_id="t2")
