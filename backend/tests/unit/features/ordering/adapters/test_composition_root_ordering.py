"""O wiring de ordering: um engine, um guard, e todo provedor da borda conectado."""

import inspect
import pathlib

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.ordering.adapters.inbound.http import dependencies, router
from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    register_ordering_error_handlers,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.ordering.adapters.out.menu.informed_menu import InformedMenu
from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "ordering_"
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/ordering/application/use_cases"
)


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def _names() -> set[str]:
    return {path.stem for path in _USE_CASES.glob("*.py") if not path.stem.startswith("_")}


def test_um_campo_por_use_case_e_o_guard() -> None:
    fields = {f for f in ApplicationDependencies.__dataclass_fields__ if f.startswith(_PREFIX)}

    assert fields == {f"{_PREFIX}{name}" for name in _names() | {"access_guard"}}


def test_os_use_cases_partilham_os_adapters_e_o_guard(deps: ApplicationDependencies) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names()]
    adapters = {
        "_tables": PostgresDiningTableRepository,
        "_services": PostgresTableServiceRepository,
        "_orders": PostgresOrderRepository,
        "_codes": RandomTableCodeGenerator,
        "_menu": InformedMenu,
    }

    for attribute, adapter in adapters.items():
        used = [getattr(u, attribute) for u in use_cases if hasattr(u, attribute)]
        assert {type(u) for u in used} == {adapter}
        assert len({id(u) for u in used}) == 1
    detail = deps.ordering_get_table_service
    engines = {id(r._engine) for r in (detail._tables, detail._services, detail._orders)}  # type: ignore[union-attr]
    assert len(engines) == 1
    assert {id(u._guard) for u in use_cases} == {id(deps.ordering_access_guard)}


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.ordering_access_guard, deps.scheduling_access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert register_ordering_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for name, provider in inspect.getmembers(router, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names()
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="ordering_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.ordering_access_guard
