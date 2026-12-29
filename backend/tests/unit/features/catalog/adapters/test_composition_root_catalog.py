"""O wiring de catalog: o mesmo grafo dos outros BCs, e só o composition root vê os adapters."""

import ast
import pathlib

import pytest

from restaurant_hub.composition_root import (
    ApplicationDependencies,
    build_http_wiring,
    wire_dependencies,
)
from restaurant_hub.features.catalog.adapters.inbound.http import dependencies
from restaurant_hub.features.catalog.adapters.inbound.http import router as router_module
from restaurant_hub.features.catalog.adapters.inbound.http.error_handlers import (
    register_catalog_error_handlers,
)
from restaurant_hub.features.catalog.adapters.out.identity.local_access_guard import (
    LocalAccessGuard,
)
from restaurant_hub.features.catalog.adapters.out.pos.local_pos_product_reader import (
    LocalPosProductReader,
)
from restaurant_hub.features.catalog.adapters.out.postgres.menu_repository import (
    PostgresMenuRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings

pytestmark = pytest.mark.unit

_SRC = pathlib.Path(__file__).resolve().parents[5] / "src" / "restaurant_hub"
_CATALOG = _SRC / "features" / "catalog"
_ADAPTERS = "restaurant_hub.features.catalog.adapters"


def _dependencias() -> ApplicationDependencies:
    """O grafo real, sem banco no ar — `create_engine` não abre conexão."""
    return wire_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]


def test_um_campo_por_use_case_mais_o_guard_e_nenhum_repositorio() -> None:
    campos = {
        nome.removeprefix("catalog_")
        for nome in ApplicationDependencies.__dataclass_fields__
        if nome.startswith("catalog_")
    }
    modulos = {
        p.stem
        for p in (_CATALOG / "application" / "use_cases").glob("*.py")
        if not p.stem.startswith("_")
    }
    assert campos == modulos | {"access_guard"}


def test_os_use_cases_dividem_os_repositorios_o_engine_e_a_decisao_de_acesso() -> None:
    deps = _dependencias()
    guard = deps.catalog_access_guard
    assert isinstance(guard, LocalAccessGuard)
    assert guard._access._authorize_action is deps.identity.authorize_action
    assert getattr(guard._authenticate_request, "__self__", None) is deps.identity.guard

    produtos = deps.catalog_create_product._products
    assert isinstance(produtos, PostgresProductRepository)
    assert produtos._engine is deps.staff_list_employees._employees._engine  # type: ignore[attr-defined]
    for use_case in (
        deps.catalog_create_product,
        deps.catalog_list_products,
        deps.catalog_update_product,
        deps.catalog_edit_menu_item,
        deps.catalog_list_menu_items,
        deps.catalog_set_sold_out,
        deps.catalog_import_pos_products,
        deps.catalog_preview_pos_import,
    ):
        assert use_case._products is produtos
        assert use_case._guard is guard

    cardapio = deps.catalog_edit_menu_item._menu
    assert isinstance(cardapio, PostgresMenuRepository)
    assert cardapio._engine is produtos._engine
    for do_cardapio in (
        deps.catalog_get_unit_menu,
        deps.catalog_list_menu_items,
        deps.catalog_set_sold_out,
    ):
        assert do_cardapio._menu is cardapio
    assert deps.catalog_get_unit_menu._guard is guard

    # Stage 10.5: as chaves e o cliente do PDV são os da sincronização.
    leitor = deps.catalog_preview_pos_import._pos_products
    assert isinstance(leitor, LocalPosProductReader)
    assert leitor._facade._credentials is deps.pos_sync_sales._credentials
    assert leitor._facade._feed is deps.pos_sync_sales._feed


def test_cada_provedor_da_borda_entrega_o_objeto_do_conteiner() -> None:
    deps = _dependencias()
    wiring = build_http_wiring(deps)
    esperado = {
        dependencies.get_access_guard: deps.catalog_access_guard,
        router_module._get_create_product: deps.catalog_create_product,
        router_module._get_list_products: deps.catalog_list_products,
        router_module._get_update_product: deps.catalog_update_product,
        router_module._get_edit_menu_item: deps.catalog_edit_menu_item,
        router_module._get_get_unit_menu: deps.catalog_get_unit_menu,
        router_module._get_list_menu_items: deps.catalog_list_menu_items,
        router_module._get_set_sold_out: deps.catalog_set_sold_out,
        router_module._get_import_pos_products: deps.catalog_import_pos_products,
        router_module._get_preview_pos_import: deps.catalog_preview_pos_import,
    }
    for provedor, objeto in esperado.items():
        assert wiring.dependency_overrides[provedor]() is objeto
    provedores_do_router = {n for n in vars(router_module) if n.startswith("_get_")}
    assert provedores_do_router == {p.__name__ for p in esperado} - {"get_access_guard"}


def test_o_router_e_o_registrador_de_erros_estao_no_wiring() -> None:
    wiring = build_http_wiring(_dependencias())
    assert router_module.router in wiring.routers
    assert register_catalog_error_handlers in wiring.register_error_handlers


def test_so_o_composition_root_importa_os_adapters_de_catalog() -> None:
    importadores = set()
    for arquivo in _SRC.rglob("*.py"):
        if arquivo.is_relative_to(_CATALOG / "adapters"):
            continue
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            alvos = [no.module or ""] if isinstance(no, ast.ImportFrom) else []
            if isinstance(no, ast.Import):
                alvos = [alias.name for alias in no.names]
            if any(alvo.startswith(_ADAPTERS) for alvo in alvos):
                importadores.add(arquivo.relative_to(_SRC).as_posix())
    assert importadores == {"composition_root.py"}
