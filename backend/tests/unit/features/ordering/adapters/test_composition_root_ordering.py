"""O wiring de ordering: um engine, um guard, e todo provedor da borda conectado."""

import inspect
import pathlib

import pytest
from pydantic import ValidationError

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.ordering.adapters.inbound.http import (
    dependencies,
    public_router,
    router,
    till_router,
)
from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    register_ordering_error_handlers,
)
from restaurant_hub.features.ordering.adapters.out.billing.local_write_permit import (
    LocalWritePermit,
)
from restaurant_hub.features.ordering.adapters.out.catalog.local_menu import LocalMenu
from restaurant_hub.features.ordering.adapters.out.catalog.local_product_codes import (
    LocalProductCodes,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.ordering.adapters.out.identity.local_module_switch import (
    LocalModuleSwitch,
)
from restaurant_hub.features.ordering.adapters.out.pos.local_till import LocalTill
from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.till_submission_repository import (
    PostgresTillSubmissionRepository,
)
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.use_cases._table_access import (
    PublicLimits,
    TableAccess,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.limits.in_memory_request_limiter import (
    InMemoryRequestLimiter,
)

pytestmark = pytest.mark.unit

_PREFIX = "ordering_"
# Os que entram pelo código da mesa, e não pelo guard (ADR 11.4.0001).
_CUSTOMER = {"get_customer_menu", "get_customer_orders", "place_customer_order"}
# O comando agendado (ADR 11.5.0001): os dois não têm rota, e o primeiro não tem ator.
_WITHOUT_ACTOR = {"list_due_till_units"}
_WITHOUT_ROUTE = {"list_due_till_units", "send_due_orders"}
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
        "_menu": LocalMenu,
        "_access": TableAccess,
        "_submissions": PostgresTillSubmissionRepository,
        "_product_codes": LocalProductCodes,
        "_till": LocalTill,
    }

    for attribute, adapter in adapters.items():
        used = [getattr(u, attribute) for u in use_cases if hasattr(u, attribute)]
        assert {type(u) for u in used} == {adapter}
        assert len({id(u) for u in used}) == 1
    detail = deps.ordering_get_table_service
    engines = {id(r._engine) for r in (detail._tables, detail._services, detail._orders)}  # type: ignore[union-attr]
    assert len(engines) == 1
    guarded = {name for name in _names() if hasattr(getattr(deps, f"{_PREFIX}{name}"), "_guard")}
    assert guarded == _names() - _CUSTOMER - _WITHOUT_ACTOR
    assert {id(getattr(deps, f"{_PREFIX}{name}")._guard) for name in guarded} == {
        id(deps.ordering_access_guard)
    }


def test_o_acesso_pelo_codigo_usa_os_repositorios_da_equipe_e_os_limites_da_configuracao() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        table_ordering_origin_limit=7,
        table_ordering_refused_limit=6,
        table_ordering_table_limit=5,
        table_ordering_order_limit=3,
    )
    deps = wire_dependencies(settings)
    access = deps.ordering_get_customer_menu._access

    assert access._tables is deps.ordering_list_tables._tables
    assert isinstance(access._limiter, InMemoryRequestLimiter)
    assert access._limits == PublicLimits(
        per_origin=7, refused_per_origin=6, per_table=5, orders_per_table=3
    )
    # O módulo desligado na rota de identity é o que fecha esta: o mesmo repositório.
    assert isinstance(access._modules, LocalModuleSwitch)
    read = access._modules._facade._read_module_settings
    assert read._module_settings is deps.identity.update_module_settings._module_settings


def test_o_pedido_sem_login_pergunta_a_billing_como_o_ponto_unico_da_api() -> None:
    settings = Settings(_env_file=None, billing_blocks_writes=True)  # type: ignore[call-arg]
    deps = wire_dependencies(settings)
    permit = deps.ordering_place_customer_order._access._permit

    assert isinstance(permit, LocalWritePermit)
    assert deps.billing_write_gate is not None
    gate_owner = deps.billing_write_gate._accepts_writes.__self__  # type: ignore[attr-defined]
    assert permit._facade is gate_owner


def test_o_cardapio_do_pedido_e_o_das_rotas_de_catalog(deps: ApplicationDependencies) -> None:
    menu = deps.ordering_place_order._menu

    assert isinstance(menu, LocalMenu)
    assert menu._facade._menu is deps.catalog.get_unit_menu._menu


@pytest.mark.parametrize("enabled", [False, True])
def test_o_caixa_e_o_pdv_das_rotas_de_pos_e_so_envia_com_a_chave_ligada(enabled: bool) -> None:
    settings = Settings(_env_file=None, pos_order_sending_enabled=enabled)  # type: ignore[call-arg]
    deps = wire_dependencies(settings)
    till = deps.ordering_send_due_orders._till

    assert isinstance(till, LocalTill)
    assert till._facade._enabled is enabled
    assert till._facade._credentials is deps.pos.sync_sales._credentials
    assert till._facade._links is deps.pos.sync_sales._links
    codes = deps.ordering_send_due_orders._product_codes
    assert isinstance(codes, LocalProductCodes)
    assert codes._facade._products is deps.catalog.create_product._products


def test_o_envio_ao_pdv_nasce_desligado() -> None:
    assert Settings(_env_file=None).pos_order_sending_enabled is False  # type: ignore[call-arg]


@pytest.mark.parametrize("limit", ["origin", "table", "order"])
def test_limite_zero_ou_negativo_impede_o_boot(limit: str) -> None:
    for value in (0, -1):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{f"table_ordering_{limit}_limit": value})  # type: ignore[arg-type, call-arg]


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.ordering_access_guard, deps.scheduling.access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert public_router.router in wiring.routers
    assert till_router.router in wiring.routers
    assert register_ordering_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for module in (router, public_router, till_router)
        for name, provider in inspect.getmembers(module, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names() - _WITHOUT_ROUTE
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="ordering_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.ordering_access_guard
