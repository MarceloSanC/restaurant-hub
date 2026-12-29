"""As leis L-CG* contra o `LocalAccessGuard`: dublês da fachada, depois a cadeia real.

A cadeia real (guard → fachada → `AuthorizeActionUseCase` sobre identity em memória) pega a
constante de permissão divergente do enum de identity e o mapa de papéis.
"""

import inspect
from typing import Final

import pytest

from restaurant_hub.features.catalog.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    PERMISSION_OPERATE_MENU,
    AccessGuard,
)
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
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
from tests.fakes.features.identity.access_principals import user_principal
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_ATOR = AccessPrincipal(user_id="user-1", tenant_id="t1")


class _SpyAccessFacade:
    """`IdentityAccessFacade` de mentira: guarda o pedido, devolve ou levanta o pré-montado."""

    def __init__(
        self, *, actor_tenant_id: str | None = "t1", error: Exception | None = None
    ) -> None:
        self.grant = AccessGrant(role="owner", actor_tenant_id=actor_tenant_id, scope_unit_id=None)
        self.error = error
        self.received: list[tuple[object, str, str | None, str | None]] = []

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


def _guard(facade: _SpyAccessFacade) -> LocalAccessGuard:
    return LocalAccessGuard(facade, lambda _: _ATOR)  # type: ignore[arg-type]


def _forma(alvo: object, metodo: str) -> list[tuple[str, object, object]]:
    return [
        (nome, parametro.kind, parametro.default)
        for nome, parametro in inspect.signature(getattr(alvo, metodo)).parameters.items()
    ]


def test_as_formas_conferem() -> None:
    for metodo in ("authenticate", "authorize_tenant", "authorize"):
        assert _forma(LocalAccessGuard, metodo) == _forma(AccessGuard, metodo)
    assert _forma(_SpyAccessFacade, "authorize") == _forma(IdentityAccessFacade, "authorize")


def test_authenticate_repassa_o_pedido_e_a_recusa_crua() -> None:
    erro = InvalidAccessTokenError()
    pedidos: list[object] = []

    def autenticar(pedido: object) -> AccessPrincipal:
        pedidos.append(pedido)
        if len(pedidos) > 1:
            raise erro
        return _ATOR

    guard = LocalAccessGuard(_SpyAccessFacade(), autenticar)  # type: ignore[arg-type]
    assert guard.authenticate("pedido") is _ATOR
    with pytest.raises(InvalidAccessTokenError) as excinfo:
        guard.authenticate("pedido")
    assert excinfo.value is erro
    assert pedidos == ["pedido", "pedido"]


@pytest.mark.parametrize("pedido", ["t1", None], ids=["nomeado", "omitido"])
def test_o_alvo_e_o_restaurante_sem_unidade_e_o_sujeito_e_o_do_token(pedido: str | None) -> None:
    facade = _SpyAccessFacade(actor_tenant_id="t-do-banco")
    escopo = _guard(facade).authorize_tenant(_ATOR, PERMISSION_MANAGE_PRODUCTS, tenant_id=pedido)
    assert (escopo.tenant_id, escopo.user_id) == ("t1", "user-1")
    assert facade.received == [(_ATOR, PERMISSION_MANAGE_PRODUCTS, "t1", None)]


def test_a_recusa_de_identity_sobe_crua() -> None:
    erro = PermissionDeniedError("hr", PERMISSION_MANAGE_PRODUCTS)
    with pytest.raises(PermissionDeniedError) as excinfo:
        _guard(_SpyAccessFacade(error=erro)).authorize_tenant(_ATOR, PERMISSION_MANAGE_PRODUCTS)
    assert excinfo.value is erro


@pytest.mark.parametrize(
    ("tenant_do_ator", "pedido"),
    [(None, None), (None, "t1"), ("", None), ("t1", "")],
    ids=["sem-tenant-omitido", "sem-tenant-nomeado", "tenant-vazio", "pedido-vazio"],
)
def test_sem_tenant_e_negado_mesmo_concedido(
    tenant_do_ator: str | None, pedido: str | None
) -> None:
    facade = _SpyAccessFacade(actor_tenant_id=tenant_do_ator)
    ator = AccessPrincipal(user_id="user-1", tenant_id=tenant_do_ator)
    with pytest.raises(PermissionDeniedError) as excinfo:
        _guard(facade).authorize_tenant(ator, PERMISSION_MANAGE_PRODUCTS, tenant_id=pedido)
    # A mensagem vai para o log (o corpo 403 é constante): papel e permissão do grant.
    assert "owner" in str(excinfo.value)
    assert PERMISSION_MANAGE_PRODUCTS in str(excinfo.value)


def test_permissao_por_unidade_nao_chega_a_identity() -> None:
    facade = _SpyAccessFacade()
    with pytest.raises(ValueError, match="'manage_schedule'"):
        _guard(facade).authorize_tenant(_ATOR, "manage_schedule")
    assert facade.received == []


def test_ator_que_nao_veio_do_guard_e_defeito_de_wiring() -> None:
    guard = _guard(_SpyAccessFacade())
    with pytest.raises(TypeError, match="object"):
        guard.authorize_tenant(object(), PERMISSION_MANAGE_PRODUCTS)
    with pytest.raises(TypeError, match="object"):
        guard.authorize(object(), PERMISSION_OPERATE_MENU, unit_id="u1")


@pytest.mark.parametrize("pedido", ["t1", None], ids=["nomeado", "omitido"])
def test_a_unidade_vai_a_identity_e_volta_no_escopo(pedido: str | None) -> None:
    facade = _SpyAccessFacade(actor_tenant_id="t-do-banco")
    escopo = _guard(facade).authorize(
        _ATOR, PERMISSION_OPERATE_MENU, tenant_id=pedido, unit_id="u1"
    )
    assert (escopo.tenant_id, escopo.unit_id, escopo.user_id) == ("t1", "u1", "user-1")
    assert facade.received == [(_ATOR, PERMISSION_OPERATE_MENU, "t1", "u1")]


def test_por_unidade_a_recusa_sobe_crua_e_o_ator_sem_tenant_e_negado() -> None:
    erro = PermissionDeniedError("hr", PERMISSION_OPERATE_MENU)
    with pytest.raises(PermissionDeniedError) as excinfo:
        _guard(_SpyAccessFacade(error=erro)).authorize(_ATOR, PERMISSION_OPERATE_MENU, unit_id="u1")
    assert excinfo.value is erro
    sem_tenant = AccessPrincipal(user_id="user-1", tenant_id=None)
    with pytest.raises(PermissionDeniedError):
        _guard(_SpyAccessFacade(actor_tenant_id=None)).authorize(
            sem_tenant, PERMISSION_OPERATE_MENU, unit_id="u1"
        )


# ---------------------------------------------------------------------------
# A cadeia real
# ---------------------------------------------------------------------------

_TENANT: Final = RestaurantId("tenant-a")
_U1: Final = UnitId("u1")
_U2: Final = UnitId("u2")
_U_ALHEIA: Final = UnitId("u-alheia")


def _cadeia(papel: Role, tenant: RestaurantId | None) -> tuple[LocalAccessGuard, AccessPrincipal]:
    """O guard como no `composition_root`, e um usuário do papel gravado em identity."""
    users, units = InMemoryUserRepository(), InMemoryUnitRepository()
    units.add(Unit(id=_U1, restaurant_id=_TENANT, name="Centro"))
    units.add(Unit(id=_U2, restaurant_id=_TENANT, name="Praia"))
    units.add(Unit(id=_U_ALHEIA, restaurant_id=RestaurantId("tenant-x"), name="Do outro"))
    user_id = UserId("user-1")
    com_vinculo = papel in {Role.MANAGER, Role.HR, Role.EMPLOYEE}
    users.add(
        User(id=user_id, email=Email("a@x.com"), role=papel, tenant_id=tenant),
        PasswordHash("hashed::x"),
        [UnitMembership(user_id=user_id, unit_id=_U1)] if com_vinculo else [],
    )
    ator = user_principal(user_id, tenant)
    fachada = IdentityAccessFacade(
        authorize_action=AuthorizeActionUseCase(users=users, units=units)
    )
    return LocalAccessGuard(fachada, lambda _: ator), ator


@pytest.mark.parametrize("papel", [Role.OWNER, Role.MANAGER])
def test_cadeia_real_dono_e_gerente_alcancam_o_restaurante(papel: Role) -> None:
    guard, ator = _cadeia(papel, _TENANT)
    escopo = guard.authorize_tenant(ator, PERMISSION_MANAGE_PRODUCTS)
    assert (str(escopo.tenant_id), escopo.user_id) == (str(_TENANT), "user-1")
    with pytest.raises(TenantNotVisibleError):
        guard.authorize_tenant(ator, PERMISSION_MANAGE_PRODUCTS, tenant_id="tenant-x")


@pytest.mark.parametrize("papel", [Role.HR, Role.EMPLOYEE, Role.PLATFORM_ADMIN])
def test_cadeia_real_os_outros_papeis_sao_negados(papel: Role) -> None:
    guard, ator = _cadeia(papel, None if papel is Role.PLATFORM_ADMIN else _TENANT)
    with pytest.raises(PermissionDeniedError):
        guard.authorize_tenant(ator, PERMISSION_MANAGE_PRODUCTS)


@pytest.mark.parametrize("papel", [Role.OWNER, Role.MANAGER, Role.HR, Role.EMPLOYEE])
def test_cadeia_real_todo_papel_opera_o_cardapio_das_suas_unidades(papel: Role) -> None:
    """O dono alcança todas; os demais, só a unidade de que são membros (u1)."""
    guard, ator = _cadeia(papel, _TENANT)
    escopo = guard.authorize(ator, PERMISSION_OPERATE_MENU, unit_id=_U1)
    assert (str(escopo.tenant_id), str(escopo.unit_id)) == (str(_TENANT), str(_U1))
    if papel is Role.OWNER:
        assert str(guard.authorize(ator, PERMISSION_OPERATE_MENU, unit_id=_U2).unit_id) == "u2"
    else:
        with pytest.raises(UnitNotVisibleError):
            guard.authorize(ator, PERMISSION_OPERATE_MENU, unit_id=_U2)
    with pytest.raises(TenantNotVisibleError):
        guard.authorize(ator, PERMISSION_OPERATE_MENU, unit_id=_U_ALHEIA)
    with pytest.raises(UnitNotVisibleError):
        guard.authorize(ator, PERMISSION_OPERATE_MENU, unit_id="nao-existe")


def test_cadeia_real_o_admin_da_plataforma_nao_opera_cardapio() -> None:
    guard, ator = _cadeia(Role.PLATFORM_ADMIN, None)
    with pytest.raises(PermissionDeniedError):
        guard.authorize(ator, PERMISSION_OPERATE_MENU, tenant_id=_TENANT, unit_id=_U1)
