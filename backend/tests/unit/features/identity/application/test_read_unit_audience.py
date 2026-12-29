"""Quem ainda alcança a unidade, do adapter de inventory ao use case (ADR 9.7.0001 §4)."""

import pytest

from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.application.facade import (
    IdentityAudienceFacade,
    UnitAudience,
)
from restaurant_hub.features.identity.application.use_cases.read_unit_audience import (
    ReadUnitAudienceUseCase,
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
from restaurant_hub.features.inventory.adapters.out.identity.local_alert_audience import (
    LocalAlertAudienceDirectory,
)
from restaurant_hub.features.inventory.application.ports.out.alert_audience_directory import (
    AlertAudience,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.inventory.domain.value_objects.identifiers import UnitId as StockUnitId
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository
from tests.fakes.features.identity.in_memory_user_repository import InMemoryUserRepository

pytestmark = pytest.mark.unit

_A, _B = RestaurantId("rest-a"), RestaurantId("rest-b")
_CENTRO = Unit(id=UnitId("centro"), restaurant_id=_A, name="Filial Centro")
_PRAIA = Unit(id=UnitId("praia"), restaurant_id=_A, name="Filial Praia")
_ALHEIA = Unit(id=UnitId("alheia"), restaurant_id=_B, name="Bistrô")
_TODOS = ("dono", "gerente", "de-praia", "rh", "garcom", "saiu", "outro-dono", "admin", "nada")


@pytest.fixture
def fachada() -> IdentityAudienceFacade:
    units, users = InMemoryUnitRepository(), InMemoryUserRepository()
    for existente in (_CENTRO, _PRAIA, _ALHEIA):
        units.add(existente)
    contas: list[tuple[str, Role, RestaurantId | None, Unit | None]] = [
        ("dono", Role.OWNER, _A, None),
        ("gerente", Role.MANAGER, _A, _CENTRO),
        ("de-praia", Role.MANAGER, _A, _PRAIA),
        ("rh", Role.HR, _A, _CENTRO),
        ("garcom", Role.EMPLOYEE, _A, _CENTRO),
        ("saiu", Role.MANAGER, _A, _CENTRO),
        ("outro-dono", Role.OWNER, _B, None),
        ("admin", Role.PLATFORM_ADMIN, None, None),
    ]
    for id_, role, tenant, unit in contas:
        user = User(id=UserId(id_), email=Email(f"{id_}@x.com"), role=role, tenant_id=tenant)
        users.add(user, PasswordHash("h"), () if unit is None else (user.link_to_unit(unit),))
        if id_ == "saiu":
            users.update_active(user.deactivate())
    return IdentityAudienceFacade(ReadUnitAudienceUseCase(users, units))


def _audiencia(
    fachada: IdentityAudienceFacade, *pedidas: str, tenant: str = _A, unidade: str = "centro"
) -> UnitAudience | None:
    return fachada.unit_audience(
        tenant_id=tenant, unit_id=unidade, permission="manage_stock", user_ids=pedidas
    )


def test_so_conta_ativa_do_restaurante_que_alcanca_a_unidade(
    fachada: IdentityAudienceFacade,
) -> None:
    assert _audiencia(fachada, *_TODOS) == UnitAudience(
        "Filial Centro", {"dono": "dono@x.com", "gerente": "gerente@x.com"}
    )


def test_so_as_contas_pedidas(fachada: IdentityAudienceFacade) -> None:
    assert _audiencia(fachada, "gerente") == UnitAudience(
        "Filial Centro", {"gerente": "gerente@x.com"}
    )
    assert _audiencia(fachada) == UnitAudience("Filial Centro", {})


@pytest.mark.parametrize(("tenant", "unidade"), [(_A, "alheia"), (_B, "centro"), (_A, "nada")])
def test_unidade_alheia_ou_inexistente_e_none(
    fachada: IdentityAudienceFacade, tenant: str, unidade: str
) -> None:
    assert _audiencia(fachada, *_TODOS, tenant=tenant, unidade=unidade) is None


def test_permissao_fora_do_vocabulario_e_defeito_de_quem_chama(
    fachada: IdentityAudienceFacade,
) -> None:
    with pytest.raises(ValueError, match="voar"):
        fachada.unit_audience(tenant_id=_A, unit_id="centro", permission="voar", user_ids=())


def test_o_adapter_de_inventory_pergunta_por_quem_cuida_do_estoque(
    fachada: IdentityAudienceFacade,
) -> None:
    """L-AA1 a L-AA3 sobre a fachada real."""
    directory = LocalAlertAudienceDirectory(fachada)
    tenant, todos = TenantId("rest-a"), frozenset(_TODOS)

    assert directory.audience_of(tenant, StockUnitId("centro"), todos) == AlertAudience(
        "Filial Centro", {"dono": "dono@x.com", "gerente": "gerente@x.com"}
    )
    assert directory.audience_of(tenant, StockUnitId("alheia"), todos) is None
