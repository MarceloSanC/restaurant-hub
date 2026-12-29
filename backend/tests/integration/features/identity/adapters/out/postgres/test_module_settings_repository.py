"""Os módulos ligados contra PostgreSQL real: a corrida e a linha antiga (Stage 13.6)."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, text

from restaurant_hub.features.identity.adapters.out.postgres.module_settings_repository import (
    PostgresModuleSettingsRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_of_work import (
    PostgresUnitOfWork,
)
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
from tests.conftest import truncar_tudo

pytestmark = pytest.mark.integration

_REST = RestaurantId("rest-a")
_PRIMEIRA = ModuleSettings(frozenset({ProductModule.SCHEDULING, ProductModule.INVENTORY}))
_SEGUNDA = ModuleSettings(frozenset({ProductModule.SCHEDULING}))
_ESPERA = 10  # segundos — teto de toda espera entre threads


@pytest.fixture
def repositorio(engine: Engine) -> PostgresModuleSettingsRepository:
    truncar_tudo(engine)
    PostgresRestaurantRepository(engine).add(Restaurant(id=_REST, name="Cantina"))
    return PostgresModuleSettingsRepository(engine)


def _esperar_a_fila(engine: Engine) -> None:
    """Volta quando alguma conexão deste banco está esperando uma trava."""
    limite = time.monotonic() + _ESPERA
    while time.monotonic() < limite:
        with engine.connect() as conexao:
            esperando = conexao.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            ).scalar_one()
        if esperando:
            return
        time.sleep(0.02)
    pytest.fail("a segunda gravação não esperou a primeira")


@pytest.mark.parametrize("versao", [0, 1])
def test_de_duas_gravacoes_simultaneas_sobre_a_mesma_versao_uma_passa(
    engine: Engine, repositorio: PostgresModuleSettingsRepository, versao: int
) -> None:
    """Intercalação forçada: a segunda começa com a primeira gravada e ainda não comitada."""
    if versao:
        repositorio.save(_REST, ModuleSettings.default(), expected_version=0)

    with ThreadPoolExecutor(max_workers=1) as executor:
        with PostgresUnitOfWork(engine).transaction():
            repositorio.save(_REST, _PRIMEIRA, expected_version=versao)
            segunda = executor.submit(repositorio.save, _REST, _SEGUNDA, expected_version=versao)
            _esperar_a_fila(engine)
        with pytest.raises(ModuleSettingsVersionConflictError) as recusa:
            segunda.result(timeout=_ESPERA)

    assert recusa.value.current_version == versao + 1
    assert repositorio.find_by_restaurant(_REST) == VersionedModuleSettings(_PRIMEIRA, versao + 1)


def test_linha_gravada_antes_de_um_modulo_existir_o_le_pelo_default(
    engine: Engine, repositorio: PostgresModuleSettingsRepository
) -> None:
    """Aceite da #358 no banco: `inventory`, `pos`, `hub` e `delivery` não havia nesta linha."""
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO module_settings (restaurant_id, modules, version) VALUES ('rest-a', "
                '\'{"scheduling": true, "timeclock": false, "extinto": true}\', 3)'
            )
        )

    lido = repositorio.find_by_restaurant(_REST)

    ligados = ModuleSettings(
        frozenset(
            {
                ProductModule.SCHEDULING,
                ProductModule.INVENTORY,
                ProductModule.POS,
                ProductModule.DELIVERY,
                ProductModule.HUB,
            }
        )
    )
    assert lido == VersionedModuleSettings(ligados, 3)
