"""A montagem de catalog: os produtos vendidos e o cardápio."""

from dataclasses import dataclass

from restaurant_hub.composition.common import Common, IdentityFacades, ModuleHttp
from restaurant_hub.features.catalog.adapters.inbound.http import (
    dependencies,
    error_handlers,
    router,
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
from restaurant_hub.features.catalog.application.facade import CatalogReadFacade
from restaurant_hub.features.catalog.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.edit_menu_item import EditMenuItemUseCase
from restaurant_hub.features.catalog.application.use_cases.get_unit_menu import GetUnitMenuUseCase
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    ImportPosProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_menu_items import (
    ListMenuItemsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import ListProductsUseCase
from restaurant_hub.features.catalog.application.use_cases.preview_pos_import import (
    PreviewPosImportUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.set_sold_out import SetSoldOutUseCase
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.pos.application.facade import PosProductFacade


@dataclass
class CatalogDependencies:
    """Os use cases de catalog e o guard das rotas."""

    create_product: CreateProductUseCase
    list_products: ListProductsUseCase
    update_product: UpdateProductUseCase
    # Stage 11.3: o cardápio.
    edit_menu_item: EditMenuItemUseCase
    get_unit_menu: GetUnitMenuUseCase
    list_menu_items: ListMenuItemsUseCase
    set_sold_out: SetSoldOutUseCase
    # Stage 10.5: a importação dos produtos do PDV.
    import_pos_products: ImportPosProductsUseCase
    preview_pos_import: PreviewPosImportUseCase
    # Anotado com o **port**, como o guard dos outros módulos.
    access_guard: AccessGuard


@dataclass(frozen=True)
class CatalogModule:
    """O contêiner das rotas e o que os outros módulos leem."""

    container: CatalogDependencies
    read: CatalogReadFacade


def wire_catalog(
    common: Common, identity: IdentityFacades, *, pos_catalog: PosProductFacade
) -> CatalogModule:
    """Monta catalog, que importa os produtos do PDV pela fachada de pos."""
    products = PostgresProductRepository(common.engine)
    menu = PostgresMenuRepository(common.engine)
    access_guard = LocalAccessGuard(
        access=identity.access, authenticate_request=identity.authenticate_request
    )
    container = CatalogDependencies(
        create_product=CreateProductUseCase(
            products=products, guard=access_guard, id_generator=common.id_generator
        ),
        list_products=ListProductsUseCase(products=products, guard=access_guard),
        update_product=UpdateProductUseCase(products=products, guard=access_guard),
        edit_menu_item=EditMenuItemUseCase(products=products, menu=menu, guard=access_guard),
        get_unit_menu=GetUnitMenuUseCase(menu=menu, guard=access_guard),
        list_menu_items=ListMenuItemsUseCase(products=products, menu=menu, guard=access_guard),
        set_sold_out=SetSoldOutUseCase(products=products, menu=menu, guard=access_guard),
        import_pos_products=ImportPosProductsUseCase(
            products=products, guard=access_guard, id_generator=common.id_generator
        ),
        preview_pos_import=PreviewPosImportUseCase(
            products=products,
            pos_products=LocalPosProductReader(pos_catalog),
            guard=access_guard,
        ),
        access_guard=access_guard,
    )
    return CatalogModule(container=container, read=CatalogReadFacade(products=products, menu=menu))


def wire_catalog_http(deps: CatalogDependencies) -> ModuleHttp:
    """As rotas de catalog."""
    return ModuleHttp(
        routers=(router.router,),
        dependency_overrides={
            dependencies.get_access_guard: lambda: deps.access_guard,
            router._get_create_product: lambda: deps.create_product,
            router._get_list_products: lambda: deps.list_products,
            router._get_update_product: lambda: deps.update_product,
            router._get_edit_menu_item: lambda: deps.edit_menu_item,
            router._get_get_unit_menu: lambda: deps.get_unit_menu,
            router._get_list_menu_items: lambda: deps.list_menu_items,
            router._get_set_sold_out: lambda: deps.set_sold_out,
            router._get_import_pos_products: lambda: deps.import_pos_products,
            router._get_preview_pos_import: lambda: deps.preview_pos_import,
        },
        register_error_handlers=(error_handlers.register_catalog_error_handlers,),
    )
