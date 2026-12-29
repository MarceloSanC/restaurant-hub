"""Os módulos de um restaurante para outro BC, sem ator (Stage 11.4, ADR 11.4.0001)."""

import pytest

from restaurant_hub.features.identity.application.dtos.commands import ReadModuleSettingsCommand
from restaurant_hub.features.identity.application.facade import IdentityModuleFacade
from restaurant_hub.features.identity.application.use_cases.read_module_settings import (
    ReadModuleSettingsUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings
from tests.fakes.features.identity.in_memory_module_settings_repository import (
    InMemoryModuleSettingsRepository,
)

pytestmark = pytest.mark.unit

_A, _B = RestaurantId("rest-a"), RestaurantId("rest-b")


@pytest.fixture
def stored() -> InMemoryModuleSettingsRepository:
    """O restaurante A ligou os pedidos em mesa e desligou o ponto; o B nunca gravou."""
    repository = InMemoryModuleSettingsRepository()
    choices = {**ModuleSettings.default().choices(), "ordering": True, "timeclock": False}
    repository.save(_A, ModuleSettings.from_choices(choices), expected_version=0)
    return repository


def test_devolve_a_escolha_gravada_ou_o_default(stored: InMemoryModuleSettingsRepository) -> None:
    use_case = ReadModuleSettingsUseCase(stored)

    mine = use_case.execute(ReadModuleSettingsCommand(_A))
    never = use_case.execute(ReadModuleSettingsCommand(_B))

    assert (mine.settings, mine.version) == (stored.module_settings[_A].settings, 1)
    assert (never.settings, never.version) == (ModuleSettings.default(), 0)


def test_a_fachada_responde_por_modulo_e_por_restaurante(
    stored: InMemoryModuleSettingsRepository,
) -> None:
    facade = IdentityModuleFacade(ReadModuleSettingsUseCase(stored))

    answers = {
        (tenant, module): facade.is_enabled(tenant_id=tenant, module=module)
        for tenant in (_A, _B)
        for module in ("ordering", "timeclock")
    }

    assert answers == {
        (_A, "ordering"): True,
        (_A, "timeclock"): False,
        (_B, "ordering"): False,
        (_B, "timeclock"): True,
    }
    with pytest.raises(ValueError, match="mesas"):
        facade.is_enabled(tenant_id=_A, module="mesas")
