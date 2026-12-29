"""O wiring do hub: os mesmos objetos que servem os vizinhos, e a borda montada."""

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.hub.adapters.inbound.http import dependencies, router
from restaurant_hub.features.hub.adapters.inbound.http.error_handlers import (
    register_hub_error_handlers,
)
from restaurant_hub.features.hub.adapters.out.identity.local_access_guard import LocalAccessGuard
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def test_o_hub_le_os_vizinhos_pelos_objetos_que_servem_as_rotas_deles(
    deps: ApplicationDependencies,
) -> None:
    overview = deps.hub.get_hub_overview
    engines = {
        id(overview._schedule._facade._schedules._engine),  # type: ignore[attr-defined]
        id(overview._staff._facade._employees._engine),  # type: ignore[attr-defined]
        id(deps.timeclock.get_attendance._records._engine),  # type: ignore[attr-defined]
    }

    assert overview._attendance._facade._get_attendance is deps.timeclock.get_attendance  # type: ignore[attr-defined]
    assert len(engines) == 1


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.hub.access_guard, deps.timeclock.access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert deps.hub.get_hub_overview._guard is ours
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert deps.hub.get_hub_overview._units._facade._get_my_account is deps.identity.get_my_account  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_a_borda_esta_montada(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)
    overrides = wiring.dependency_overrides

    assert router.router in wiring.routers
    assert register_hub_error_handlers in wiring.register_error_handlers
    assert overrides[router._get_get_hub_overview]() is deps.hub.get_hub_overview
    assert overrides[dependencies.get_access_guard]() is deps.hub.access_guard


def test_provedor_sem_wiring_diz_qual_falta() -> None:
    with pytest.raises(RuntimeError, match="hub_get_hub_overview"):
        router._get_get_hub_overview()
    with pytest.raises(RuntimeError, match="hub_access_guard"):
        dependencies.get_access_guard()
