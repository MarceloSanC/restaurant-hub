"""Ler e gravar os módulos ligados do restaurante (Stage 13.6, ADR 13.6.0001)."""

import pytest

from restaurant_hub.features.identity.application.dtos.commands import (
    GetModuleSettingsCommand,
    UpdateModuleSettingsCommand,
)
from restaurant_hub.features.identity.application.errors import (
    ModuleSettingsVersionConflictError,
    TenantScopeRequiredError,
)
from restaurant_hub.features.identity.application.use_cases.get_module_settings import (
    GetModuleSettingsUseCase,
)
from restaurant_hub.features.identity.application.use_cases.update_module_settings import (
    UpdateModuleSettingsUseCase,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import (
    ModuleSettings,
    ProductModule,
)
from tests.fakes.features.identity.in_memory_module_settings_repository import (
    InMemoryModuleSettingsRepository,
)
from tests.fakes.features.identity.stub_action_authorizers import RecordingActionAuthorizer

pytestmark = pytest.mark.unit

_ATOR = UserId("dono")
_REST_A = RestaurantId("rest-a")
_REST_B = RestaurantId("rest-b")
_SO_ESCALA = ModuleSettings(frozenset({ProductModule.SCHEDULING}))


@pytest.fixture
def repositorio() -> InMemoryModuleSettingsRepository:
    return InMemoryModuleSettingsRepository()


def _ler(
    repositorio: InMemoryModuleSettingsRepository, tenant: RestaurantId | None
) -> tuple[ModuleSettings, int]:
    resultado = GetModuleSettingsUseCase(repositorio, RecordingActionAuthorizer()).execute(
        GetModuleSettingsCommand(actor_id=_ATOR, tenant_id=tenant)
    )
    return resultado.settings, resultado.version


def _gravar(
    repositorio: InMemoryModuleSettingsRepository,
    settings: ModuleSettings,
    expected_version: int,
    tenant: RestaurantId | None = _REST_A,
) -> tuple[ModuleSettings, int]:
    resultado = UpdateModuleSettingsUseCase(repositorio, RecordingActionAuthorizer()).execute(
        UpdateModuleSettingsCommand(
            actor_id=_ATOR, tenant_id=tenant, settings=settings, expected_version=expected_version
        )
    )
    return resultado.settings, resultado.version


def test_quem_nunca_gravou_le_o_default_na_versao_zero(
    repositorio: InMemoryModuleSettingsRepository,
) -> None:
    assert _ler(repositorio, _REST_A) == (ModuleSettings.default(), 0)


def test_grava_no_restaurante_do_command_e_so_nele(
    repositorio: InMemoryModuleSettingsRepository,
) -> None:
    assert _gravar(repositorio, _SO_ESCALA, 0) == (_SO_ESCALA, 1)

    assert _ler(repositorio, _REST_A) == (_SO_ESCALA, 1)
    assert _ler(repositorio, _REST_B) == (ModuleSettings.default(), 0)


def test_a_segunda_edicao_sobre_a_mesma_versao_e_recusada_e_nada_muda(
    repositorio: InMemoryModuleSettingsRepository,
) -> None:
    _gravar(repositorio, _SO_ESCALA, 0)

    with pytest.raises(ModuleSettingsVersionConflictError) as recusa:
        _gravar(repositorio, ModuleSettings.default(), 0)

    assert (recusa.value.expected_version, recusa.value.current_version) == (0, 1)
    assert _ler(repositorio, _REST_A) == (_SO_ESCALA, 1)


def test_sem_restaurante_nao_le_nem_grava(repositorio: InMemoryModuleSettingsRepository) -> None:
    """O autorizador de mentira concede: a guarda do use case não depende dele."""
    with pytest.raises(TenantScopeRequiredError):
        _ler(repositorio, None)
    with pytest.raises(TenantScopeRequiredError):
        _gravar(repositorio, _SO_ESCALA, 0, tenant=None)
    assert repositorio.module_settings == {}
