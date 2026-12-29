"""O ator de sistema e a marca da emissão (issue #75, ADR 0.0.0037).

A herança pelos tradutores dos outros BCs está em
`tests/unit/features/test_access_guards_inherit_actor_rules.py`.
"""

import ast
import configparser
import dataclasses
import inspect
import pathlib

import pytest
from fastapi import Request

from restaurant_hub.composition.common import IdentityFacades, ModuleHttp
from restaurant_hub.composition_root import ApplicationDependencies, HttpWiring
from restaurant_hub.features.identity.adapters.inbound.http.dependencies import IdentityGuard
from restaurant_hub.features.identity.application.dtos.access_principal import (
    AccessPrincipal,
    is_issued,
    issue_user_principal,
)
from restaurant_hub.features.identity.application.errors import (
    InvalidAccessTokenError,
    PermissionDeniedError,
    RestaurantNotFoundError,
    TenantNotVisibleError,
    TenantScopeRequiredError,
    UnitNotVisibleError,
    UnitScopeRequiredError,
)
from restaurant_hub.features.identity.application.facade import (
    AccessGrant,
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
from restaurant_hub.features.identity.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.identity.domain.value_objects import system_purpose
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose
from tests.fakes.features.identity.fake_token_issuer import FakeTokenIssuer
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_BACKEND = pathlib.Path(__file__).resolve().parents[5]
_SRC = _BACKEND / "src" / "restaurant_hub"
_ISSUERS = "restaurant_hub.features.identity.application.dtos.access_principal"


@pytest.fixture
def restaurants() -> InMemoryRestaurantRepository:
    repository = InMemoryRestaurantRepository()
    repository.add(Restaurant(id=RestaurantId("t1"), name="Um"))
    return repository


@pytest.fixture
def actor(
    restaurants: InMemoryRestaurantRepository, monkeypatch: pytest.MonkeyPatch
) -> AccessPrincipal:
    """Uma finalidade com uma permissão por unidade e uma do restaurante inteiro."""
    monkeypatch.setitem(
        system_purpose._PURPOSE_PERMISSIONS,
        SystemPurpose.SALES_SYNC,
        frozenset({Permission.MANAGE_STOCK, Permission.MANAGE_PRODUCTS}),
    )
    return _issuer(restaurants).issue("sales_sync", tenant_id="t1")


def _issuer(restaurants: InMemoryRestaurantRepository) -> IdentitySystemActorFacade:
    return IdentitySystemActorFacade(IssueSystemActorUseCase(restaurants))


def _access() -> IdentityAccessFacade:
    units = InMemoryUnitRepository()
    units.add(Unit(id=UnitId("u1"), restaurant_id=RestaurantId("t1"), name="Centro"))
    units.add(Unit(id=UnitId("x1"), restaurant_id=RestaurantId("t2"), name="Outra"))
    return IdentityAccessFacade(AuthorizeActionUseCase(users=InMemoryUserRepository(), units=units))


# --- a emissão ---------------------------------------------------------------


def test_o_ator_nasce_preso_ao_restaurante_e_a_finalidade(
    restaurants: InMemoryRestaurantRepository,
) -> None:
    actor = _issuer(restaurants).issue("sales_sync", tenant_id="t1")

    assert actor == AccessPrincipal(
        user_id="system:sales_sync", tenant_id="t1", system_purpose="sales_sync"
    )
    assert actor.acting_tenant_id is None
    assert is_issued(actor)


def test_restaurante_inexistente_nao_ganha_ator(restaurants: InMemoryRestaurantRepository) -> None:
    with pytest.raises(RestaurantNotFoundError, match="t9"):
        _issuer(restaurants).issue("sales_sync", tenant_id="t9")


@pytest.mark.parametrize("tenant_id", ["", "  ", "t1\x00"])
def test_restaurante_invalido_e_recusado_antes_do_repositorio(
    restaurants: InMemoryRestaurantRepository, tenant_id: str
) -> None:
    with pytest.raises(InvalidIdentifierError):
        _issuer(restaurants).issue("sales_sync", tenant_id=tenant_id)
    assert restaurants.find_calls == 0


@pytest.mark.parametrize("purpose", ["", "*", "owner", "SALES_SYNC"])
def test_finalidade_fora_do_conjunto_e_defeito(
    restaurants: InMemoryRestaurantRepository, purpose: str
) -> None:
    with pytest.raises(ValueError, match="SystemPurpose"):
        _issuer(restaurants).issue(purpose, tenant_id="t1")


# --- a marca -----------------------------------------------------------------


def test_so_a_emissao_marca_e_alterar_o_ator_perde_a_marca() -> None:
    issued = issue_user_principal(user_id="u", tenant_id="t", acting_tenant_id=None)
    by_hand = AccessPrincipal(user_id="u", tenant_id="t")

    assert is_issued(issued)
    assert by_hand == issued
    assert not is_issued(by_hand)
    assert not is_issued(dataclasses.replace(issued))
    assert not is_issued(dataclasses.replace(issued, system_purpose="sales_sync"))
    with pytest.raises(TypeError):
        AccessPrincipal(user_id="u", tenant_id="t", issued_by_identity=True)  # type: ignore[call-arg]
    with pytest.raises(dataclasses.FrozenInstanceError):
        by_hand.issued_by_identity = True  # type: ignore[misc]


# --- a decisão ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("permission", "unit_id"),
    [("manage_stock", "u1"), ("manage_products", None), ("manage_products", "u1")],
)
def test_concede_no_restaurante_dele(
    actor: AccessPrincipal, permission: str, unit_id: str | None
) -> None:
    grant = _access().authorize(actor, permission, tenant_id="t1", unit_id=unit_id)

    assert grant == AccessGrant(
        role="system:sales_sync", actor_tenant_id="t1", scope_unit_id=unit_id
    )


@pytest.mark.parametrize(
    ("permission", "tenant_id", "unit_id", "refusal"),
    [
        ("manage_staff", "t1", "u1", PermissionDeniedError),
        ("manage_platform", "t1", None, PermissionDeniedError),
        ("manage_stock", None, "u1", TenantScopeRequiredError),
        ("manage_products", "t2", None, TenantNotVisibleError),
        ("manage_stock", "t2", "x1", TenantNotVisibleError),
        ("manage_stock", "t1", None, UnitScopeRequiredError),
        ("manage_stock", "t1", "x1", TenantNotVisibleError),
        ("manage_stock", "t1", "fantasma", UnitNotVisibleError),
        # Precedência: a permissão antes do tenant, o tenant antes da unidade.
        ("manage_staff", "t2", None, PermissionDeniedError),
        ("manage_stock", "t2", None, TenantNotVisibleError),
    ],
)
def test_nega_fora_da_finalidade_e_do_restaurante(
    actor: AccessPrincipal,
    permission: str,
    tenant_id: str | None,
    unit_id: str | None,
    refusal: type[Exception],
) -> None:
    with pytest.raises(refusal) as raised:
        _access().authorize(actor, permission, tenant_id=tenant_id, unit_id=unit_id)
    assert type(raised.value) is refusal


def test_o_sujeito_de_sistema_num_token_e_so_uma_conta_inexistente(
    actor: AccessPrincipal,
) -> None:
    """O que faz o ator ser de sistema é a emissão, não o texto do sujeito."""
    from_token = issue_user_principal(
        user_id=actor.user_id, tenant_id=actor.tenant_id, acting_tenant_id=None
    )

    with pytest.raises(InvalidAccessTokenError):
        _access().authorize(from_token, "manage_stock", tenant_id="t1", unit_id="u1")


# --- a borda HTTP não emite --------------------------------------------------


def test_o_guard_http_recusa_um_ator_de_sistema_como_credencial(actor: AccessPrincipal) -> None:
    authorize = AuthorizeActionUseCase(
        users=InMemoryUserRepository(), units=InMemoryUnitRepository()
    )

    with pytest.raises(InvalidAccessTokenError):
        IdentityGuard(FakeTokenIssuer(), authorize).authenticate_principal(actor)
    assert not isinstance(actor, Request)


_SYSTEM_NAMES = frozenset(
    {
        "issue_system_principal",
        "issue_system_actor",
        "IssueSystemActorUseCase",
        "IdentitySystemActorFacade",
    }
)


def _names(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.alias):
            found.update(node.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            found.update((node.module or "").split("."))
    return found


def test_nenhuma_borda_http_nomeia_a_emissao_de_sistema() -> None:
    http = [
        *_SRC.glob("features/*/adapters/inbound/http/**/*.py"),
        *_SRC.glob("shared/infrastructure/http/**/*.py"),
        _SRC / "main.py",
    ]
    assert len(http) > len(list((_SRC / "features").glob("*/adapters/inbound/http")))

    assert [p for p in http if _names(p.read_text(encoding="utf-8")) & _SYSTEM_NAMES] == []


def _containers() -> list[type]:
    """O contêiner da borda, os de cada módulo dentro dele, e o que cada módulo lê de identity."""
    nested = [f.type for f in dataclasses.fields(ApplicationDependencies)]
    modules = [t for t in nested if isinstance(t, type) and dataclasses.is_dataclass(t)]
    assert len(modules) == len(list((_SRC / "features").glob("*/application")))
    return [ApplicationDependencies, HttpWiring, ModuleHttp, IdentityFacades, *modules]


@pytest.mark.parametrize("container", _containers())
def test_o_que_a_borda_http_recebe_nao_carrega_o_emissor(container: type) -> None:
    """O `composition_root` monta a borda e os comandos; o emissor não entra no que a borda lê."""
    types = {str(annotation) for annotation in inspect.get_annotations(container).values()}

    assert types
    assert [t for t in types if any(name in t for name in _SYSTEM_NAMES)] == []


@pytest.mark.parametrize(
    "source",
    [
        "from a.dtos.access_principal import issue_system_principal",
        "from a.use_cases import issue_system_actor",
        "from a.use_cases.issue_system_actor import X",
        "import a.use_cases.issue_system_actor as x",
        "facade.IdentitySystemActorFacade(x)",
    ],
)
def test_a_varredura_ve_a_emissao_plantada(source: str) -> None:
    assert _names(source) & _SYSTEM_NAMES


def test_o_contrato_nomeia_os_unicos_emissores() -> None:
    parser = configparser.ConfigParser()
    parser.read(_BACKEND / ".importlinter", encoding="utf-8")
    contract = parser["importlinter:contract:identity-principal-issuers"]
    identity = "restaurant_hub.features.identity"

    assert contract["type"] == "protected"
    assert contract["protected_modules"].split() == [_ISSUERS]
    assert set(contract["allowed_importers"].split()) == {
        f"{identity}.application.facade",
        f"{identity}.application.use_cases.issue_system_actor",
        f"{identity}.adapters.inbound.http.dependencies",
    }
