"""O wiring de delivery: um engine, um guard, e todo provedor da borda conectado."""

import inspect
import pathlib

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.delivery.adapters.inbound.http import (
    dependencies,
    pos_import_router,
    router,
)
from restaurant_hub.features.delivery.adapters.inbound.http.error_handlers import (
    register_delivery_error_handlers,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.delivery.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    PostgresDeliveryRunRepository,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "delivery_"
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/delivery/application/use_cases"
)


@pytest.fixture(scope="module")
def deps() -> ApplicationDependencies:
    """O grafo real, sem banco no ar: `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


# Roda pelo comando, sem rota e sem ator (ADR 12.1.0002).
_WITHOUT_ROUTE = "erase_customer_data"


def _names() -> set[str]:
    return {path.stem for path in _USE_CASES.glob("*.py") if not path.stem.startswith("_")}


def _routed() -> set[str]:
    return _names() - {_WITHOUT_ROUTE}


def test_um_campo_por_use_case_e_o_guard() -> None:
    fields = {f for f in ApplicationDependencies.__dataclass_fields__ if f.startswith(_PREFIX)}

    assert fields == {f"{_PREFIX}{name}" for name in _names() | {"access_guard"}}


def test_os_use_cases_partilham_os_adapters_e_o_guard(deps: ApplicationDependencies) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names()]
    deliveries = deps.delivery_dispatch_delivery._deliveries
    couriers = deps.delivery_dispatch_delivery._couriers
    runs = deps.delivery_dispatch_delivery._runs

    assert isinstance(couriers, PostgresCourierRepository)
    assert isinstance(deliveries, PostgresDeliveryRepository)
    assert isinstance(runs, PostgresDeliveryRunRepository)
    assert couriers._engine is deliveries._engine is runs._engine
    assert {id(u._runs) for u in use_cases if hasattr(u, "_runs")} == {id(runs)}
    assert {id(u._couriers) for u in use_cases if hasattr(u, "_couriers")} == {id(couriers)}
    assert {id(u._deliveries) for u in use_cases if hasattr(u, "_deliveries")} == {id(deliveries)}
    assert {id(u._guard) for u in use_cases if hasattr(u, "_guard")} == {
        id(deps.delivery_access_guard)
    }


def test_o_unico_use_case_sem_guard_e_o_do_comando(deps: ApplicationDependencies) -> None:
    without = {n for n in _names() if not hasattr(getattr(deps, f"{_PREFIX}{n}"), "_guard")}

    assert without == {_WITHOUT_ROUTE}


def test_o_fuso_vem_do_repositorio_de_unidades_de_identity(deps: ApplicationDependencies) -> None:
    reader = deps.delivery_list_deliveries._timezones

    assert isinstance(reader, LocalUnitTimezoneReader)
    assert reader._units._get_unit_timezone._units is deps.identity_authorize_action._units


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.delivery_access_guard, deps.scheduling_access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert pos_import_router.router in wiring.routers
    assert register_delivery_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for module in (router, pos_import_router)
        for name, provider in inspect.getmembers(module, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _routed()
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="delivery_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.delivery_access_guard


def test_os_pedidos_do_pdv_usam_as_chaves_e_a_loja_de_pos(deps: ApplicationDependencies) -> None:
    """Stage 12.5 — a mesma ligação da sincronização, e o mesmo banco das entregas."""
    use_case = deps.delivery_import_pos_orders
    facade = use_case._pos._facade  # type: ignore[attr-defined]

    assert facade._credentials is deps.pos_sync_sales._credentials
    assert facade._links is deps.pos_sync_sales._links
    engine = deps.delivery_create_delivery._deliveries._engine  # type: ignore[attr-defined]
    assert use_case._orders._engine is engine  # type: ignore[attr-defined]
