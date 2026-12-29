"""Todo `LocalAccessGuard` herda as regras do ator de identity (ADR 0.0.0037, issues #75 e #76).

A regra mora na fachada de acesso, e o tradutor de cada BC não a repete. O que prova a herança é
esta varredura, **derivada das pastas**: um BC novo com o seu `local_access_guard.py` entra nela
sem ninguém lembrar. A cadeia é a de produção: tradutor, fachada e
`AuthorizeActionUseCase`, sobre os repositórios em memória de identity.

As permissões de cada BC saem das constantes `PERMISSION_*` do port dele, e só contam as que o
dono exerce: é o controle positivo, sem o qual a recusa não provaria nada.
"""

import importlib
import pathlib
from types import ModuleType
from typing import Any, Final

import pytest

from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.errors import (
    ActorNotIssuedError,
    PermissionDeniedError,
    TenantNotVisibleError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
)
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    IdentitySystemActorFacade,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    AuthorizeActionUseCase,
)
from restaurant_hub.features.identity.application.use_cases.issue_system_actor import (
    IssueSystemActorUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.identity.domain.value_objects import system_purpose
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
from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose
from tests.fakes.features.identity.access_principals import NOT_ISSUED, user_principal
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_FEATURES = pathlib.Path(__file__).resolve().parents[3] / "src" / "restaurant_hub" / "features"
_ADAPTER = "adapters/out/identity/local_access_guard.py"
_BCS = sorted(path.parents[3].name for path in _FEATURES.glob(f"*/{_ADAPTER}"))
_METHODS = ("authorize", "authorize_tenant")
_TENANT, _OTHER = RestaurantId("tenant-a"), RestaurantId("tenant-x")
_INVALID: Final = {"vazio": "", "so-espaco": " \t", "nul": "\x00", "nul-no-meio": "u\x001"}


class _Chain:
    """O tradutor de um BC sobre identity em memória, com um dono e o emissor de sistema."""

    def __init__(self, bc: str) -> None:
        self.users, self.units = InMemoryUserRepository(), InMemoryUnitRepository()
        restaurants = InMemoryRestaurantRepository()
        for tenant, unit in ((_TENANT, "u1"), (_OTHER, "x1")):
            restaurants.add(Restaurant(id=tenant, name=tenant))
            self.units.add(Unit(id=UnitId(unit), restaurant_id=tenant, name=unit))
        self.users.add(
            User(id=UserId("dono"), email=Email("d@x.com"), role=Role.OWNER, tenant_id=_TENANT),
            PasswordHash("hashed::x"),
            [],
        )
        package = f"restaurant_hub.features.{bc}"
        self.port: ModuleType = importlib.import_module(
            f"{package}.application.ports.out.access_guard"
        )
        adapter = importlib.import_module(f"{package}.adapters.out.identity.local_access_guard")
        self.owner: AccessPrincipal = user_principal("dono", _TENANT)
        self.guard: Any = adapter.LocalAccessGuard(
            IdentityAccessFacade(AuthorizeActionUseCase(users=self.users, units=self.units)),
            lambda _: self.owner,
        )
        self.system_actors = IdentitySystemActorFacade(IssueSystemActorUseCase(restaurants))

    def call(self, actor: object, method: str, permission: str, **target: str) -> object:
        """A operação do tradutor; só `authorize` recebe unidade."""
        if method == "authorize":
            target.setdefault("unit_id", "u1")
        return getattr(self.guard, method)(actor, permission, **target)

    def operations(self) -> list[tuple[str, str]]:
        """Os pares (operação, permissão) deste BC que o dono exerce."""
        names = sorted(v for k, v in vars(self.port).items() if k.startswith("PERMISSION_"))
        found = []
        for method in _METHODS:
            if not hasattr(self.guard, method):
                continue
            for name in names:
                try:
                    self.call(self.owner, method, name)
                except (PermissionDeniedError, ValueError):
                    continue  # do papel de outro, ou fora do conjunto do port
                found.append((method, name))
        return found


@pytest.fixture(params=_BCS)
def chain(request: pytest.FixtureRequest) -> _Chain:
    return _Chain(request.param)


def test_a_varredura_encontra_os_bcs_e_cada_um_tem_operacao_que_o_dono_exerce() -> None:
    assert {"catalog", "inventory", "scheduling", "staff"} <= set(_BCS)
    for bc in _BCS:
        chain = _Chain(bc)
        methods = {method for method in _METHODS if hasattr(chain.guard, method)}
        assert methods, bc
        assert {method for method, _ in chain.operations()} == methods, bc


@pytest.mark.parametrize("case", NOT_ISSUED)
def test_ator_que_identity_nao_emitiu_e_recusado(chain: _Chain, case: str) -> None:
    for method, permission in chain.operations():
        chain.units.find_calls = 0
        forged = NOT_ISSUED[case](chain.owner)
        # O tradutor recusa o que nem é um ator; a fachada, o ator que ela não emitiu.
        expected = ActorNotIssuedError if isinstance(forged, AccessPrincipal) else TypeError

        with pytest.raises(expected) as refusal:
            chain.call(forged, method, permission)

        assert type(refusal.value) is expected
        assert chain.units.find_calls == 0


@pytest.mark.parametrize("value", _INVALID.values(), ids=_INVALID)
def test_identificador_invalido_e_recusado_antes_do_repositorio(chain: _Chain, value: str) -> None:
    for method, permission in chain.operations():
        chain.units.find_calls = 0
        targets = ["tenant_id", *(["unit_id"] if method == "authorize" else [])]
        for target in targets:
            with pytest.raises(InvalidIdentifierError):
                chain.call(chain.owner, method, permission, **{target: value})
        assert chain.units.find_calls == 0


def test_o_ator_de_sistema_passa_pelo_tradutor_so_com_a_permissao_e_no_seu_restaurante(
    chain: _Chain, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O caminho do comando agendado: emite, chama o mesmo `AccessGuard`, sem o tradutor saber."""
    actor = chain.system_actors.issue("timeclock_sync", tenant_id=_TENANT)
    for method, permission in chain.operations():
        # A finalidade sem esta permissão, qualquer que seja o conjunto de produção.
        monkeypatch.setitem(
            system_purpose._PURPOSE_PERMISSIONS,
            SystemPurpose.TIMECLOCK_SYNC,
            frozenset(Permission) - {Permission(permission)},
        )
        with pytest.raises(PermissionDeniedError):
            chain.call(actor, method, permission)

        monkeypatch.setitem(
            system_purpose._PURPOSE_PERMISSIONS,
            SystemPurpose.TIMECLOCK_SYNC,
            frozenset({Permission(permission)}),
        )
        if method == "authorize_tenant" and Permission(permission) not in TENANT_WIDE_PERMISSIONS:
            # O dono passa por bypass de unidade (`manage_tenant`); o ator de sistema não tem um.
            with pytest.raises(UnitScopeRequiredError):
                chain.call(actor, method, permission)
            monkeypatch.undo()
            continue
        scope = chain.call(actor, method, permission)
        assert getattr(scope, "tenant_id", None) == _TENANT
        assert getattr(scope, "user_id", "system:timeclock_sync") == "system:timeclock_sync"

        with pytest.raises(TenantNotVisibleError):
            chain.call(actor, method, permission, tenant_id=_OTHER)
        if method == "authorize":
            with pytest.raises(TenantNotVisibleError):
                chain.call(actor, method, permission, unit_id="x1")
            with pytest.raises(UnitNotVisibleError):
                chain.call(actor, method, permission, unit_id="fantasma")
        monkeypatch.undo()
