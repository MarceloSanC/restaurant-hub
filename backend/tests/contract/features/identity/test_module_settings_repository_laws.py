"""Contrato de `ModuleSettingsRepository` — a mesma suíte no fake e no Postgres (Stage 13.6)."""

import pytest

from restaurant_hub.features.identity.application.errors import (
    ModuleSettingsVersionConflictError,
)
from restaurant_hub.features.identity.application.ports.out.module_settings_repository import (
    VersionedModuleSettings,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import (
    ModuleSettings,
    ProductModule,
)
from tests.contract.features.identity.conftest import Repositorios

pytestmark = pytest.mark.contract

_A = RestaurantId("rest-a")
_B = RestaurantId("rest-b")
_UMA = ModuleSettings(frozenset({ProductModule.SCHEDULING, ProductModule.INVENTORY}))
_OUTRA = ModuleSettings(frozenset({ProductModule.SCHEDULING}))


@pytest.fixture(autouse=True)
def _restaurantes(repos: Repositorios) -> None:
    for restaurante in (_A, _B):
        repos.restaurantes.add(Restaurant(id=restaurante, name="Cantina"))


def test_quem_nunca_gravou_nao_tem_configuracao(repos: Repositorios) -> None:
    assert repos.modulos.find_by_restaurant(_A) is None


def test_cada_gravacao_sobe_a_versao_e_substitui_a_anterior(repos: Repositorios) -> None:
    assert repos.modulos.save(_A, _UMA, expected_version=0) == 1
    assert repos.modulos.find_by_restaurant(_A) == VersionedModuleSettings(_UMA, 1)

    assert repos.modulos.save(_A, _OUTRA, expected_version=1) == 2  # noqa: PLR2004
    assert repos.modulos.find_by_restaurant(_A) == VersionedModuleSettings(_OUTRA, 2)


@pytest.mark.parametrize("esperada", [-1, 0, 2])
def test_versao_que_nao_e_a_gravada_e_recusada_sem_gravar(
    repos: Repositorios, esperada: int
) -> None:
    repos.modulos.save(_A, _UMA, expected_version=0)

    with pytest.raises(ModuleSettingsVersionConflictError) as recusa:
        repos.modulos.save(_A, _OUTRA, expected_version=esperada)

    assert (recusa.value.expected_version, recusa.value.current_version) == (esperada, 1)
    assert repos.modulos.find_by_restaurant(_A) == VersionedModuleSettings(_UMA, 1)


def test_versao_esperada_de_quem_nunca_gravou_e_zero(repos: Repositorios) -> None:
    with pytest.raises(ModuleSettingsVersionConflictError) as recusa:
        repos.modulos.save(_A, _UMA, expected_version=1)

    assert recusa.value.current_version == 0
    assert repos.modulos.find_by_restaurant(_A) is None


def test_gravar_um_restaurante_nao_toca_o_outro(repos: Repositorios) -> None:
    repos.modulos.save(_A, _UMA, expected_version=0)
    repos.modulos.save(_B, _OUTRA, expected_version=0)

    repos.modulos.save(_A, _OUTRA, expected_version=1)

    assert repos.modulos.find_by_restaurant(_B) == VersionedModuleSettings(_OUTRA, 1)
