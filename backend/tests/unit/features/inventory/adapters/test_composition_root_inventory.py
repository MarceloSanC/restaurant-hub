"""O wiring de inventory: um engine, um guard, e todo provedor da borda conectado."""

import inspect
import pathlib

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.inventory.adapters.inbound.http import (
    dependencies,
    invoices_router,
    replenishment_router,
    router,
    sales_depletions_router,
)
from restaurant_hub.features.inventory.adapters.inbound.http.error_handlers import (
    register_inventory_error_handlers,
)
from restaurant_hub.features.inventory.adapters.out.catalog.local_product_read_adapter import (
    LocalProductReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.inventory.adapters.out.identity.local_unit_timezone_reader import (
    LocalUnitTimezoneReader,
)
from restaurant_hub.features.inventory.adapters.out.nfe.xml_invoice_reader import XmlInvoiceReader
from restaurant_hub.features.inventory.adapters.out.pos.local_sales_read_adapter import (
    LocalSalesReadAdapter,
)
from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.invoice_repository import (
    PostgresInvoiceRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.recipe_repository import (
    PostgresRecipeRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.sales_depletion_repository import (
    PostgresSalesDepletionRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.supplier_item_link_repository import (
    PostgresSupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.application.use_cases._replenishment_notice import (
    ReplenishmentNotifier,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_PREFIX = "inventory_"
_USE_CASES = (
    pathlib.Path(__file__).resolve().parents[5]
    / "src/restaurant_hub/features/inventory/application/use_cases"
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
    entries = deps.inventory_record_count._entries
    ingredients = deps.inventory_record_count._ingredients

    assert isinstance(ingredients, PostgresIngredientRepository)
    assert isinstance(entries, PostgresStockEntryRepository)
    assert ingredients._engine is entries._engine
    assert {id(u._ingredients) for u in use_cases if hasattr(u, "_ingredients")} == {
        id(ingredients)
    }
    assert {id(u._entries) for u in use_cases if hasattr(u, "_entries")} == {id(entries)}
    assert {id(u._guard) for u in use_cases} == {id(deps.inventory_access_guard)}


def test_os_use_cases_da_nota_partilham_o_engine_e_o_leitor(deps: ApplicationDependencies) -> None:
    receive, preview = deps.inventory_receive_invoice, deps.inventory_preview_invoice
    invoices, links = receive._invoices, receive._links

    assert isinstance(invoices, PostgresInvoiceRepository)
    assert isinstance(links, PostgresSupplierItemLinkRepository)
    assert isinstance(receive._reader, XmlInvoiceReader)
    assert preview._reader is receive._reader
    ledger = deps.inventory_record_count._entries
    assert isinstance(ledger, PostgresStockEntryRepository)
    assert invoices._engine is links._engine is ledger._engine
    others = (preview, deps.inventory_list_invoices, deps.inventory_reverse_invoice)
    assert {id(u._invoices) for u in others} == {id(invoices)}
    of_links = (preview, deps.inventory_link_supplier_item, deps.inventory_set_not_stock)
    assert {id(u._links) for u in of_links} == {id(links)}


def test_a_ficha_le_o_produto_pelo_repositorio_das_rotas_de_catalog(
    deps: ApplicationDependencies,
) -> None:
    use_cases = [getattr(deps, f"{_PREFIX}{name}") for name in _names()]
    products = deps.inventory_save_recipe._products
    recipes = deps.inventory_save_recipe._recipes

    assert isinstance(products, LocalProductReadAdapter)
    assert products._facade._products is deps.catalog_list_products._products
    assert {id(u._products) for u in use_cases if hasattr(u, "_products")} == {id(products)}
    assert isinstance(recipes, PostgresRecipeRepository)
    assert recipes._engine is deps.inventory_record_count._entries._engine  # type: ignore[attr-defined]
    assert {id(u._recipes) for u in use_cases if hasattr(u, "_recipes")} == {id(recipes)}


def test_a_baixa_do_dia_le_a_venda_pelo_repositorio_das_rotas_de_pos(
    deps: ApplicationDependencies,
) -> None:
    for use_case in (deps.inventory_deplete_sales_day, deps.inventory_get_sales_depletion):
        sources, depletions = use_case._sources, use_case._depletions

        assert isinstance(sources.sales, LocalSalesReadAdapter)
        assert sources.sales._facade._sales is deps.pos_read_sales_day._sales
        assert isinstance(sources.timezones, LocalUnitTimezoneReader)
        assert sources.products is deps.inventory_save_recipe._products
        assert sources.recipes is deps.inventory_save_recipe._recipes
        assert sources.ingredients is deps.inventory_record_count._ingredients
        assert isinstance(depletions, PostgresSalesDepletionRepository)
        assert depletions._engine is deps.inventory_record_count._entries._engine  # type: ignore[attr-defined]


def test_todo_repositorio_que_lanca_no_livro_avisa_o_mesmo_ouvinte(
    deps: ApplicationDependencies,
) -> None:
    """L-SE7: um repositório novo com `LedgerWriter` próprio e outro ouvinte reprova aqui."""
    ports = {
        id(port): port
        for name in _names()
        for port in vars(getattr(deps, f"{_PREFIX}{name}")).values()
    }
    listeners = [port._ledger._on_recorded for port in ports.values() if hasattr(port, "_ledger")]
    minimum = 3  # o lançamento avulso, a nota e a venda do dia

    assert len(listeners) >= minimum
    notifier = listeners[0].__self__
    assert isinstance(notifier, ReplenishmentNotifier)
    assert all(listener == notifier.entries_recorded for listener in listeners)
    assert notifier._points is deps.inventory_set_reorder_point._points
    assert notifier._alerts is deps.inventory_set_stock_alert._alerts
    assert notifier._email_sender is deps.identity.request_password_reset._email_sender


def test_a_decisao_de_acesso_e_a_mesma_dos_outros_bcs(deps: ApplicationDependencies) -> None:
    ours, theirs = deps.inventory_access_guard, deps.scheduling.access_guard

    assert isinstance(ours, LocalAccessGuard)
    assert ours._access._authorize_action is theirs._access._authorize_action  # type: ignore[attr-defined]
    assert ours._authenticate_request == theirs._authenticate_request  # type: ignore[attr-defined]


def test_o_router_e_o_mapa_de_erros_estao_montados(deps: ApplicationDependencies) -> None:
    wiring = build_http_wiring(deps)

    assert router.router in wiring.routers
    assert invoices_router.router in wiring.routers
    assert sales_depletions_router.router in wiring.routers
    assert replenishment_router.router in wiring.routers
    assert register_inventory_error_handlers in wiring.register_error_handlers


def test_todo_provedor_da_borda_tem_o_seu_objeto(deps: ApplicationDependencies) -> None:
    overrides = build_http_wiring(deps).dependency_overrides
    providers = {
        name.removeprefix("_get_"): provider
        for module in (router, invoices_router, sales_depletions_router, replenishment_router)
        for name, provider in inspect.getmembers(module, inspect.isfunction)
        if name.startswith("_get_")
    }

    assert set(providers) == _names()
    for name, provider in providers.items():
        with pytest.raises(RuntimeError, match=f"{_PREFIX}{name}"):
            provider()
        assert overrides[provider]() is getattr(deps, f"{_PREFIX}{name}")
    with pytest.raises(RuntimeError, match="inventory_access_guard"):
        dependencies.get_access_guard()
    assert overrides[dependencies.get_access_guard]() is deps.inventory_access_guard
